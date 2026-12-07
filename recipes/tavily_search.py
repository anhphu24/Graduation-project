"""Bounded Tavily source search; results are unreviewed recipe candidates."""

import ipaddress
import json
import logging
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache


logger = logging.getLogger(__name__)
PUBLIC_FIELDS = ('source_title', 'source_url', 'source_site',
                 'original_dish_name', 'cuisine', 'search_product_id')
ENGLISH_INGREDIENTS = {
    'キャベツ': 'cabbage', '鶏むね肉': 'chicken breast', '玉ねぎ': 'onion',
    'にんじん': 'carrot', 'トマト': 'tomato', 'じゃがいも': 'potato',
    '豚こま切れ肉': 'pork', '牛乳': 'milk', 'しめじ': 'mushroom',
    'ピーマン': 'bell pepper', 'うどん': 'udon', '豆腐': 'tofu',
}


class SearchUnavailable(Exception):
    """The configured free-tier search could not return usable results."""


def is_configured():
    return (settings.FOOD_RESCUE_SEARCH_PROVIDER == 'tavily'
            and bool(settings.FOOD_RESCUE_SEARCH_API_KEY))


def _safe_source_url(value):
    if not isinstance(value, str) or len(value) > 500:
        return None
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if (parsed.scheme != 'https' or not host or parsed.username or parsed.password
                or parsed.port or parsed.fragment or len(host) > 253):
            return None
    except ValueError:
        return None
    if ('.' not in host or host == 'localhost'
            or host.endswith(('.local', '.internal', '.test', '.invalid', '.example'))):
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return None
    return value


def _search_once(query, language):
    body = {
        'query': query[:160], 'search_depth': 'basic', 'topic': 'general',
        'max_results': 4, 'chunks_per_source': 1, 'language': language,
        'filter_by_language': True, 'auto_parameters': False,
        'include_answer': False, 'include_raw_content': False,
        'include_images': False, 'safe_search': True,
    }
    request = Request('https://api.tavily.com/search',
                      data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                      headers={'Authorization': f'Bearer {settings.FOOD_RESCUE_SEARCH_API_KEY}',
                               'Content-Type': 'application/json'},
                      method='POST')
    try:
        with urlopen(request, timeout=settings.FOOD_RESCUE_SEARCH_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise SearchUnavailable('Search provider returned an error.')
            raw = response.read(64_001)
        if len(raw) > 64_000:
            raise SearchUnavailable('Search response is too large.')
        payload = json.loads(raw)
    except HTTPError as error:
        logger.warning('Tavily search returned HTTP %s.', error.code)
        raise SearchUnavailable('Search provider request failed.') from error
    except (URLError, TimeoutError, UnicodeError, ValueError) as error:
        raise SearchUnavailable('Search provider request failed.') from error
    if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
        raise SearchUnavailable('Invalid search response.')
    return payload['results'][:4]


def search_candidates(branch_id, inventory, product_ids=()):
    """Search at most twice, using current branch inventory supplied by the caller."""
    if not is_configured():
        raise SearchUnavailable('Search provider is not configured.')
    by_id = {item['product_id']: item for item in inventory}
    if product_ids and not set(product_ids).issubset(by_id):
        raise ValueError('Selected products must be available at this branch.')
    eligible = [by_id[product_id] for product_id in product_ids] if product_ids else inventory
    if not eligible:
        return []
    prioritized = sorted(eligible, key=lambda item: (
        not item['near_expiry_eligible'], item['expiry_date'], item['product_id']))[:2]
    selected = prioritized[0]
    key = f'food-rescue-tavily:{branch_id}:{",".join(str(item["product_id"]) for item in prioritized)}'
    cached = cache.get(key)
    if cached is not None:
        return cached
    names = [item['name'][:100] for item in prioritized]
    japanese = ' '.join(names)
    english = ' '.join(ENGLISH_INGREDIENTS.get(name, name) for name in names)
    candidates = []
    seen = set()
    for language, query in (
        ('ja', f'{japanese} 料理 レシピ 材料 作り方'),
        ('en', f'{english} established dish recipe ingredients instructions'),
    ):
        try:
            hits = _search_once(query, language)
        except SearchUnavailable:
            if candidates:
                break
            cache.set(key, [], timeout=60)
            raise
        for item in hits:
            if not isinstance(item, dict):
                continue
            url = _safe_source_url(item.get('url'))
            title = item.get('title')
            if not url or not isinstance(title, str) or not title.strip() or len(title) > 180:
                continue
            excerpt = item.get('content')
            recipe_text = f'{title} {excerpt if isinstance(excerpt, str) else ""}'.casefold()
            if not any(marker in recipe_text for marker in
                       ('レシピ', '作り方', '料理', 'recipe', 'ingredients', 'cookbook')):
                continue
            if url in seen:
                continue
            seen.add(url)
            candidates.append({
                'source_title': title.strip(), 'source_url': url,
                'source_site': urlsplit(url).hostname,
                'original_dish_name': title.strip(), 'cuisine': None,
                'search_product_id': selected['product_id'],
                'language': language,
                # A bounded search excerpt is used only to help produce a private draft.
                'snippet': excerpt[:350] if isinstance(excerpt, str) else '',
            })
    cache.set(key, candidates, timeout=600 if candidates else 120)
    return candidates


def public_references(candidates):
    """Never return search excerpts or inferred licensing to customers."""
    return [{name: item[name] for name in PUBLIC_FIELDS} for item in candidates]
