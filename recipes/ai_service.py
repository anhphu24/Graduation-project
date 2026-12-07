"""Bounded, server-side AI recipe suggestions and private draft creation."""

import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from catalog.api_services import visible_lots_for_branch
from recipes.api_services import public_recipes
from recipes.models import Recipe, RecipeIngredient, RecipeStep


class ProviderUnavailable(Exception):
    """No provider is configured, or a bounded provider call failed."""


class InvalidAIResponse(Exception):
    """Provider output failed strict server-side validation."""


logger = logging.getLogger(__name__)


def _schema(kind):
    if kind == 'rank':
        return {'type': 'object', 'additionalProperties': False,
                'required': ['recipe_ids'], 'properties': {
                    'recipe_ids': {'type': 'array', 'maxItems': 10, 'items': {'type': 'integer'}}}}
    ingredient = {'type': 'object', 'additionalProperties': False,
                  'required': ['product_id', 'quantity_label', 'required', 'ingredient_role'],
                  'properties': {'product_id': {'type': 'integer'},
                                 'quantity_label': {'type': 'string'},
                                 'required': {'type': 'boolean'},
                                 'ingredient_role': {'type': 'string'}}}
    step = {'type': 'object', 'additionalProperties': False,
            'required': ['title', 'description', 'duration_minutes'],
            'properties': {'title': {'type': 'string'}, 'description': {'type': 'string'},
                           'duration_minutes': {'type': 'integer'}}}
    return {'type': 'object', 'additionalProperties': False,
            'required': ['title', 'description', 'instructions', 'cook_minutes', 'servings',
                         'ingredients', 'steps'],
            'properties': {'title': {'type': 'string'}, 'description': {'type': 'string'},
                           'instructions': {'type': 'string'},
                           'cook_minutes': {'type': 'integer'}, 'servings': {'type': 'integer'},
                           'ingredients': {'type': 'array', 'minItems': 1, 'maxItems': 12,
                                           'items': ingredient},
                           'steps': {'type': 'array', 'minItems': 1, 'maxItems': 12,
                                     'items': step}}}


def _provider(kind, inventory, recipes=(), selected_product_ids=()):
    """Call Gemini generateContent only when explicitly configured by the operator."""
    if (settings.FOOD_RESCUE_AI_PROVIDER != 'gemini' or not settings.FOOD_RESCUE_AI_API_KEY
            or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', settings.FOOD_RESCUE_AI_MODEL)):
        raise ProviderUnavailable('AI provider is not configured.')
    prompt = ('日本の家庭料理を提案してください。期限が近く食品ロス削減の対象となる商品を優先してください。'
              '入力にない商品・価格・在庫・期限は作らないでください。'
              '期限切れ商品、加熱不足などの食品安全上の危険を避けてください。'
              '出典や伝統料理としての由来を推測で作らず、元資料がない新規案は独自案として扱ってください。'
              'ランキングでは候補のレシピIDのみ返してください。新規レシピは候補の商品IDのみ使用してください。')
    body = {'systemInstruction': {'parts': [{'text': prompt}]},
            'contents': [{'role': 'user', 'parts': [{'text': json.dumps({
                'task': kind, 'available_products': inventory,
                'approved_recipes': recipes,
                'selected_product_ids': selected_product_ids}, ensure_ascii=False)}]}],
            'generationConfig': {'responseMimeType': 'application/json',
                                 'responseJsonSchema': _schema(kind),
                                 'maxOutputTokens': 1200}}
    request = Request('https://generativelanguage.googleapis.com/v1beta/models/'
                      f'{settings.FOOD_RESCUE_AI_MODEL}:generateContent',
                      data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                      headers={'x-goog-api-key': settings.FOOD_RESCUE_AI_API_KEY,
                               'Content-Type': 'application/json'}, method='POST')
    try:
        with urlopen(request, timeout=settings.FOOD_RESCUE_AI_TIMEOUT_SECONDS) as result:
            if result.status != 200:
                raise ProviderUnavailable('AI provider returned an error.')
            raw = result.read(128_001)
            if len(raw) > 128_000:
                raise ProviderUnavailable('AI provider response is too large.')
        response = json.loads(raw)
        if not isinstance(response, dict) or not isinstance(response.get('candidates'), list):
            raise InvalidAIResponse('Invalid provider response.')
        texts = [part['text'] for item in response.get('candidates', [])
                 if item.get('finishReason') == 'STOP'
                 for part in item.get('content', {}).get('parts', []) if 'text' in part]
        if len(texts) != 1:
            raise InvalidAIResponse('Expected exactly one structured response.')
        return json.loads(texts[0])
    except HTTPError as error:
        logger.warning('Gemini %s request returned HTTP %s.', kind, error.code)
        raise ProviderUnavailable('AI provider request failed.') from error
    except (URLError, TimeoutError, UnicodeError, json.JSONDecodeError) as error:
        raise ProviderUnavailable('AI provider request failed.') from error
    except (KeyError, TypeError, AttributeError) as error:
        raise InvalidAIResponse('Invalid provider response.') from error


def branch_inventory(branch_id, prioritized_product_ids=()):
    """Small, current, recommendation-enabled branch snapshot; never includes identity."""
    base = visible_lots_for_branch(branch_id).filter(recommendation_enabled=True)
    prioritized = list(base.filter(product_id__in=prioritized_product_ids).order_by(
        'expiry_date', 'id')[:24])
    lots = prioritized + list(base.order_by('-waste_reduction_eligible', 'expiry_date', 'id')[:80])
    products = {}
    for lot in lots:
        if lot.product_id not in products:
            products[lot.product_id] = {'product_id': lot.product_id,
                                        'name': lot.product.name[:100],
                                        'category': lot.product.category[:60],
                                        'sale_price_yen': str(lot.sale_price),
                                        'expiry_date': lot.expiry_date.isoformat(),
                                        'near_expiry_eligible': lot.waste_reduction_eligible}
        if len(products) >= 40:
            break
    return list(products.values())


def available_approved_recipes(branch_id, product_ids=()):
    available = visible_lots_for_branch(branch_id).filter(
        recommendation_enabled=True).values('product_id')
    missing = RecipeIngredient.objects.filter(recipe_id=OuterRef('pk'), required=True).exclude(
        product_id__in=available)
    queryset = public_recipes().filter(ingredients__product_id__in=available).annotate(
        missing_required=Exists(missing)).filter(missing_required=False).distinct()
    if product_ids:
        queryset = queryset.filter(ingredients__product_id__in=product_ids).distinct()
    return list(queryset.order_by('-created_at', '-id')[:20])


def recommend(branch_id, product_ids=()):
    inventory = branch_inventory(branch_id, product_ids)
    allowed = {item['product_id'] for item in inventory}
    if not set(product_ids).issubset(allowed):
        raise ValueError('Selected products must be available at this branch.')
    candidates = available_approved_recipes(branch_id, product_ids)
    inventory_by_id = {item['product_id']: item for item in inventory}
    ingredient_ids = {
        item.pk: list(item.ingredients.values_list('product_id', flat=True)[:12])
        for item in candidates
    }

    def priority(recipe):
        items = [inventory_by_id[product_id] for product_id in ingredient_ids[recipe.pk]
                 if product_id in inventory_by_id]
        return (-sum(bool(item['near_expiry_eligible']) for item in items),
                min((item['expiry_date'] for item in items), default='9999-12-31'))

    fallback = sorted(candidates, key=priority)[:10]
    if not candidates:
        return 'stored_fallback', [], '利用できるレシピがありません。'
    try:
        response = _provider('rank', inventory, [
            {'id': item.pk, 'title': item.title[:100], 'cook_minutes': item.cook_minutes,
             'servings': item.servings,
             'ingredient_product_ids': ingredient_ids[item.pk]}
            for item in candidates], list(product_ids))
        if not isinstance(response, dict) or set(response) != {'recipe_ids'}:
            raise InvalidAIResponse('Unexpected ranking structure.')
        ids = response['recipe_ids']
        if not isinstance(ids, list) or len(ids) > 10 or any(type(value) is not int for value in ids):
            raise InvalidAIResponse('Invalid ranking identifiers.')
        if len(ids) != len(set(ids)):
            raise InvalidAIResponse('Invalid ranking identifiers.')
        lookup = {recipe.pk: recipe for recipe in candidates}
        if not ids or any(value not in lookup for value in ids):
            raise InvalidAIResponse('Ranking references unavailable recipes.')
        ranked = [lookup[value] for value in ids]
        # Honor the near-expiry invariant; AI order resolves only equal-priority ties.
        return 'live_ai', sorted(ranked, key=priority), None
    except (ProviderUnavailable, InvalidAIResponse):
        return 'stored_fallback', fallback, 'AI提案を利用できないため、承認済みのレシピを表示しています。'


def create_draft(branch_id, product_ids):
    inventory = branch_inventory(branch_id, product_ids)
    allowed = {item['product_id'] for item in inventory}
    if not product_ids or not set(product_ids).issubset(allowed):
        raise ValueError('Select currently available branch products.')
    key = f'food-rescue-ai-draft:{branch_id}:{",".join(map(str, sorted(product_ids)))}'
    if not cache.add(key, True, timeout=60):
        raise ValueError('A matching generation request was submitted recently.')
    try:
        response = _provider('draft', [item for item in inventory if item['product_id'] in product_ids])
        draft = validate_draft(response, allowed=set(product_ids))
        with transaction.atomic():
            current = {item['product_id'] for item in branch_inventory(branch_id, product_ids)}
            if not set(product_ids).issubset(current):
                raise InvalidAIResponse('Selected products are no longer available.')
            recipe = Recipe.objects.create(
                title=draft['title'], description=draft['description'],
                instructions=draft['instructions'], source=Recipe.Source.AI,
                origin_kind=Recipe.OriginKind.AI_ORIGINAL,
                is_customer_approved=False, generated_at=timezone.now(),
                cook_minutes=draft['cook_minutes'], servings=draft['servings'])
            for index, item in enumerate(draft['ingredients']):
                RecipeIngredient.objects.create(recipe=recipe, product_id=item['product_id'],
                    quantity_label=item['quantity_label'], required=item['required'],
                    ingredient_role=item['ingredient_role'], sort_order=index)
            for index, item in enumerate(draft['steps'], 1):
                RecipeStep.objects.create(recipe=recipe, step_number=index,
                    title=item['title'], description=item['description'],
                    duration_minutes=item['duration_minutes'])
        return recipe
    except Exception:
        cache.delete(key)
        raise


def validate_draft(value, *, allowed):
    fields = {'title', 'description', 'instructions', 'cook_minutes', 'servings',
              'ingredients', 'steps'}
    if not isinstance(value, dict) or set(value) != fields:
        raise InvalidAIResponse('Unexpected recipe structure.')
    for name, limit, required in [('title', 180, True), ('description', 2000, False),
                                  ('instructions', 4000, True)]:
        item = value[name]
        if not isinstance(item, str) or len(item) > limit or (required and not item.strip()):
            raise InvalidAIResponse(f'Invalid {name}.')
    if type(value['cook_minutes']) is not int or not 1 <= value['cook_minutes'] <= 240:
        raise InvalidAIResponse('Invalid cooking time.')
    if type(value['servings']) is not int or not 1 <= value['servings'] <= 12:
        raise InvalidAIResponse('Invalid servings.')
    ingredients, steps = value['ingredients'], value['steps']
    if not isinstance(ingredients, list) or not 1 <= len(ingredients) <= 12 or not isinstance(steps, list) or not 1 <= len(steps) <= 12:
        raise InvalidAIResponse('Ingredients and steps are required.')
    ids = set()
    for item in ingredients:
        if not isinstance(item, dict) or set(item) != {'product_id', 'quantity_label', 'required', 'ingredient_role'}:
            raise InvalidAIResponse('Invalid ingredient structure.')
        product_id = item['product_id']
        if type(product_id) is not int or product_id not in allowed or product_id in ids:
            raise InvalidAIResponse('Unknown or repeated product.')
        ids.add(product_id)
        if not isinstance(item['quantity_label'], str) or not 1 <= len(item['quantity_label'].strip()) <= 80 or type(item['required']) is not bool or not isinstance(item['ingredient_role'], str) or not 1 <= len(item['ingredient_role'].strip()) <= 20:
            raise InvalidAIResponse('Invalid ingredient values.')
    if not any(item['required'] for item in ingredients):
        raise InvalidAIResponse('At least one required ingredient is needed.')
    for item in steps:
        if not isinstance(item, dict) or set(item) != {'title', 'description', 'duration_minutes'}:
            raise InvalidAIResponse('Invalid step structure.')
        if not isinstance(item['title'], str) or not 1 <= len(item['title'].strip()) <= 180 or not isinstance(item['description'], str) or not 1 <= len(item['description'].strip()) <= 2000 or type(item['duration_minutes']) is not int or not 0 <= item['duration_minutes'] <= 240:
            raise InvalidAIResponse('Invalid step values.')
    return value
