"""AI endpoints use deterministic provider output and real PostgreSQL model rules."""

import json
from datetime import timedelta
from decimal import Decimal
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError as ModelValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Profile
from catalog.models import ProductMaster, StoreLot
from recipes.ai_service import InvalidAIResponse, ProviderUnavailable, _provider, validate_draft
from recipes.discovery import DiscoveryUnavailable
from recipes.models import Recipe, RecipeIngredient, RecipeStep
from recipes.tavily_search import SearchUnavailable, _search_once, search_candidates
from stores.models import Branch, Chain, Membership


@override_settings(FOOD_RESCUE_SEARCH_PROVIDER='', FOOD_RESCUE_SEARCH_API_KEY='')
class AIRecipeApiTests(TestCase):
    def setUp(self):
        cache.clear()
        user_model = get_user_model()
        self.customer = user_model.objects.create_user('ai-customer', password='sample-password')
        self.manager = user_model.objects.create_user('ai-manager', password='sample-password')
        self.staff = user_model.objects.create_user('ai-staff', password='sample-password')
        Profile.objects.create(user=self.customer, role='customer')
        Profile.objects.create(user=self.manager, role='shop')
        Profile.objects.create(user=self.staff, role='shop')
        self.chain = Chain.objects.create(name='AI chain')
        self.branch = Branch.objects.create(chain=self.chain, name='Tokyo', address='Tokyo',
                                            store_code='AI-1', partner_type='supermarket')
        self.other_branch = Branch.objects.create(chain=self.chain, name='Osaka', address='Osaka',
                                                  store_code='AI-2', partner_type='supermarket')
        Membership.objects.create(user=self.manager, chain=self.chain, branch=self.branch,
                                  active=True, permission_role='manager')
        Membership.objects.create(user=self.staff, chain=self.chain, branch=self.branch,
                                  active=True, permission_role='staff')
        self.product = ProductMaster.objects.create(chain=self.chain, name='トマト',
                                                    category='野菜', stock_unit='個')
        self.lot = self.make_lot(self.branch, self.product, 'AI-LOT')
        self.recipe = Recipe.objects.create(title='トマトスープ', instructions='加熱する。',
                                            source='editorial', is_customer_approved=True)
        RecipeIngredient.objects.create(recipe=self.recipe, product=self.product,
                                        ingredient_role='main', quantity_label='1個')
        RecipeStep.objects.create(recipe=self.recipe, step_number=1,
                                  title='加熱', description='十分に加熱する。')
        self.client = APIClient()
        self.recommend_url = f'/api/v1/branches/{self.branch.pk}/recipes/ai/recommendations'
        self.draft_url = f'/api/v1/branches/{self.branch.pk}/recipes/ai/drafts'
        self.discovery_url = f'/api/v1/branches/{self.branch.pk}/recipes/discoveries'

    def make_lot(self, branch, product, code, **changes):
        data = dict(branch=branch, product=product, lot_code=code, quantity=3,
                    regular_price=Decimal('250.00'), sale_price=Decimal('180.00'),
                    expiry_date=timezone.localdate() + timedelta(days=1),
                    date_kind=StoreLot.DateKind.BEST_BEFORE, recommendation_enabled=True)
        data.update(changes)
        return StoreLot.objects.create(**data)

    def post(self, url, user, data):
        self.client.force_authenticate(user=user)
        return self.client.post(url, data, format='json')

    def draft_payload(self):
        return {'title': 'AIトマトスープ', 'description': '新鮮な材料で調理',
                'instructions': '食材を洗って十分に加熱する。', 'cook_minutes': 20,
                'servings': 2, 'ingredients': [{'product_id': self.product.pk,
                                               'quantity_label': '1個', 'required': True,
                                               'ingredient_role': 'main'}],
                'steps': [{'title': '準備', 'description': 'トマトを洗う。',
                           'duration_minutes': 5}]}

    @patch('recipes.ai_service._provider')
    def test_live_ranking_only_approved_available_recipe_ids(self, provider):
        provider.return_value = {'recipe_ids': [self.recipe.pk]}
        response = self.post(self.recommend_url, self.customer,
                             {'product_ids': [self.product.pk]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['mode'], 'live_ai')
        self.assertEqual([item['id'] for item in response.data['recipes']], [self.recipe.pk])
        self.assertNotIn('quantity', str(provider.call_args))

    @patch('recipes.ai_service._provider')
    def test_near_expiry_priority_and_ingredient_ids_are_server_controlled(self, provider):
        self.lot.waste_reduction_eligible = True
        self.lot.save(update_fields=['waste_reduction_eligible'])
        second_product = ProductMaster.objects.create(chain=self.chain, name='乾物', stock_unit='個')
        self.make_lot(self.branch, second_product, 'LATER',
                      expiry_date=timezone.localdate() + timedelta(days=30))
        second = Recipe.objects.create(title='乾物料理', instructions='加熱する。',
                                       source='editorial', is_customer_approved=True)
        RecipeIngredient.objects.create(recipe=second, product=second_product,
                                        ingredient_role='main', quantity_label='1個')
        provider.return_value = {'recipe_ids': [second.pk, self.recipe.pk]}
        result = self.post(self.recommend_url, self.customer, {})
        self.assertEqual([item['id'] for item in result.data['recipes']],
                         [self.recipe.pk, second.pk])
        submitted = provider.call_args.args[2]
        self.assertEqual({item['id']: item['ingredient_product_ids'] for item in submitted},
                         {self.recipe.pk: [self.product.pk], second.pk: [second_product.pk]})
        provider.side_effect = ProviderUnavailable('timeout')
        fallback = self.post(self.recommend_url, self.customer, {})
        self.assertEqual([item['id'] for item in fallback.data['recipes']],
                         [self.recipe.pk, second.pk])

    @patch('recipes.ai_service._provider')
    def test_unknown_unapproved_and_cross_branch_ids_fall_back_safely(self, provider):
        hidden = Recipe.objects.create(title='非公開', instructions='加熱', source='ai',
                                       is_customer_approved=False)
        RecipeIngredient.objects.create(recipe=hidden, product=self.product,
                                        ingredient_role='main', quantity_label='1個')
        for invalid_id in (hidden.pk, 999999):
            provider.return_value = {'recipe_ids': [invalid_id]}
            result = self.post(self.recommend_url, self.customer, {})
            self.assertEqual(result.data['mode'], 'stored_fallback')
            self.assertEqual([item['id'] for item in result.data['recipes']], [self.recipe.pk])
        wrong_branch = f'/api/v1/branches/{self.other_branch.pk}/recipes/ai/recommendations'
        self.assertEqual(self.post(wrong_branch, self.customer,
                                   {'product_ids': [self.product.pk]}).status_code, 400)

    @patch('recipes.ai_service._provider')
    def test_expired_and_unavailable_stock_never_recommended(self, provider):
        self.lot.expiry_date = timezone.localdate() - timedelta(days=1)
        self.lot.save()
        response = self.post(self.recommend_url, self.customer, {})
        self.assertEqual(response.data['recipes'], [])
        provider.assert_not_called()
        self.assertEqual(self.post(self.recommend_url, self.customer,
                                   {'product_ids': [self.product.pk]}).status_code, 400)

    @patch('recipes.ai_service._provider', side_effect=ProviderUnavailable('timeout'))
    def test_timeout_and_rate_limit_fallback_without_claiming_ai(self, provider):
        response = self.post(self.recommend_url, self.customer, {})
        self.assertEqual(response.data['mode'], 'stored_fallback')
        self.assertEqual(len(response.data['recipes']), 1)
        for _ in range(5):
            self.assertEqual(self.post(self.recommend_url, self.customer, {}).status_code, 200)
        self.assertEqual(self.post(self.recommend_url, self.customer, {}).status_code, 429)

    @override_settings(FOOD_RESCUE_AI_PROVIDER='', FOOD_RESCUE_AI_API_KEY='',
                       FOOD_RESCUE_AI_MODEL='')
    def test_unconfigured_provider_never_sends_external_request(self):
        with patch('recipes.ai_service.urlopen') as network:
            response = self.post(self.recommend_url, self.customer, {})
        self.assertEqual(response.data['mode'], 'stored_fallback')
        network.assert_not_called()
        self.assertNotIn('FOOD_RESCUE_AI_API_KEY', str(response.data))

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key')
    @patch('recipes.ai_service._provider')
    def test_private_draft_requires_management_role_and_approval(self, provider):
        provider.return_value = self.draft_payload()
        self.assertEqual(self.post(self.draft_url, self.customer,
                                   {'product_ids': [self.product.pk]}).status_code, 403)
        self.assertEqual(self.post(self.draft_url, self.staff,
                                   {'product_ids': [self.product.pk]}).status_code, 403)
        response = self.post(self.draft_url, self.manager, {'product_ids': [self.product.pk]})
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data['is_customer_approved'])
        recipe = Recipe.objects.get(pk=response.data['id'])
        self.assertEqual(recipe.source, Recipe.Source.AI)
        self.assertEqual(recipe.origin_kind, Recipe.OriginKind.AI_ORIGINAL)
        self.assertIsNotNone(recipe.generated_at)
        self.assertEqual(recipe.steps.count(), 1)
        self.assertEqual(self.client.get(f'/api/v1/recipes/{recipe.pk}').status_code, 404)
        self.assertEqual(self.post(self.draft_url, self.manager,
                                   {'product_ids': [self.product.pk]}).status_code, 400)

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key')
    @patch('recipes.ai_service._provider')
    def test_invalid_draft_does_not_persist_and_retry_is_possible(self, provider):
        invalid = self.draft_payload()
        invalid['ingredients'][0]['product_id'] = 999999
        provider.return_value = invalid
        baseline = Recipe.objects.count()
        self.assertEqual(self.post(self.draft_url, self.manager,
                                   {'product_ids': [self.product.pk]}).status_code, 503)
        self.assertEqual(self.post(self.draft_url, self.manager,
                                   {'product_ids': [self.product.pk]}).data['error']['code'],
                         'SERVICE_UNAVAILABLE')
        self.assertEqual(Recipe.objects.count(), baseline)
        provider.return_value = self.draft_payload()
        self.assertEqual(self.post(self.draft_url, self.manager,
                                   {'product_ids': [self.product.pk]}).status_code, 201)

    def test_unknown_fields_and_anonymous_access_rejected(self):
        self.assertEqual(self.client.post(self.recommend_url, {}, format='json').status_code, 401)
        self.assertEqual(self.post(self.recommend_url, self.customer,
                                   {'generate_draft': True}).status_code, 400)
        self.assertEqual(self.post(self.recommend_url, self.customer, ['invalid']).status_code, 400)

    @override_settings(FOOD_RESCUE_AI_PROVIDER='', FOOD_RESCUE_AI_API_KEY='')
    def test_session_post_requires_csrf_on_customer_and_staff_paths(self):
        customer_client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(customer_client.login(username='ai-customer', password='sample-password'))
        self.assertEqual(customer_client.post(self.recommend_url, {}, format='json').status_code, 403)
        customer_client.get('/api/v1/auth/csrf')
        token = customer_client.cookies['csrftoken'].value
        self.assertEqual(customer_client.post(self.recommend_url, {}, format='json',
                                              HTTP_X_CSRFTOKEN=token).status_code, 200)
        staff_client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(staff_client.login(username='ai-manager', password='sample-password'))
        self.assertEqual(staff_client.post(self.draft_url, {'product_ids': [self.product.pk]},
                                            format='json').status_code, 403)
        staff_client.get('/api/v1/auth/csrf')
        token = staff_client.cookies['csrftoken'].value
        response = staff_client.post(self.draft_url, {'product_ids': [self.product.pk]},
                                     format='json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['error']['code'], 'SERVICE_UNAVAILABLE')

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-secret')
    @patch('recipes.ai_service.urlopen')
    def test_gemini_adapter_uses_bounded_structured_request_without_pii(self, network):
        result = MagicMock()
        result.status = 200
        result.read.return_value = b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"{\\"recipe_ids\\":[1]}"}]}}]}'
        network.return_value.__enter__.return_value = result
        self.assertEqual(_provider('rank', [{'product_id': 1}], [{'id': 1}]), {'recipe_ids': [1]})
        request = network.call_args.args[0]
        self.assertIn('gemini-3.5-flash-lite:generateContent', request.full_url)
        self.assertNotIn('test-secret', request.full_url)
        self.assertNotIn('test-secret', request.data.decode())
        self.assertIn('responseJsonSchema', request.data.decode())
        self.assertLessEqual(network.call_args.kwargs['timeout'], 30)

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-secret')
    @patch('recipes.ai_service.urlopen')
    def test_gemini_http_error_logs_kind_and_status_and_preserves_fallback(self, network):
        network.side_effect = HTTPError('https://example.invalid/generateContent',
                                        503, 'Service Unavailable', None, None)
        with self.assertLogs('recipes.ai_service', level='WARNING') as captured:
            response = self.post(self.recommend_url, self.customer, {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['mode'], 'stored_fallback')
        self.assertEqual(len(network.call_args_list), 1)
        self.assertIn('HTTP 503', captured.output[0])
        self.assertNotIn('test-secret', str(captured.output))

    def test_draft_schema_rejects_extra_fields_and_invalid_product(self):
        draft = self.draft_payload()
        draft['campaign_discount'] = 100
        with self.assertRaises(InvalidAIResponse):
            validate_draft(draft, allowed={self.product.pk})
        draft.pop('campaign_discount')
        draft['ingredients'][0]['product_id'] = -1
        with self.assertRaises(InvalidAIResponse):
            validate_draft(draft, allowed={self.product.pk})

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_admin_reviewer_can_inspect_ingredient_and_preparation_step(self):
        admin_user = get_user_model().objects.create_superuser(
            'ai-reviewer', 'reviewer@example.test', 'sample-password')
        client = APIClient()
        client.force_login(admin_user)
        response = client.get(f'/admin/recipes/recipe/{self.recipe.pk}/change/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'トマト')
        self.assertContains(response, '十分に加熱する。')

    @patch('recipes.discovery._get_json')
    def test_discovery_prioritizes_japanese_and_keeps_international_references(self, fetch):
        def catalogue(host, parameters):
            if 'list' in parameters:
                title = '料理本/トマトパスタ' if host.startswith('ja.') else 'Cookbook:Italian Tomato Soup'
                return {'search': [{'pageid': 41 if host.startswith('ja.') else 42,
                                    'title': title}]}
            title = '料理本/トマトパスタ' if host.startswith('ja.') else 'Cookbook:Italian Tomato Soup'
            return {'pages': [{'pageid': 41 if host.startswith('ja.') else 42,
                               'title': title,
                               'fullurl': 'https://' + host + '/wiki/' +
                                          ('料理本/トマトパスタ' if host.startswith('ja.')
                                           else 'Cookbook:Italian_Tomato_Soup'),
                               'revisions': [{'slots': {'main': {'content':
                                   '材料 作り方' if host.startswith('ja.')
                                   else 'Ingredients Procedure'}}}]}]}
        fetch.side_effect = catalogue
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['references']), 2)
        self.assertTrue(response.data['references'][0]['source_url'].startswith(
            'https://ja.wikibooks.org/wiki/'))
        self.assertEqual(response.data['references'][1]['cuisine'], 'イタリア')
        self.assertEqual(response.data['references'][1]['search_product_id'], self.product.pk)

    @patch('recipes.discovery._get_json')
    def test_discovery_drops_fabricated_urls_and_title_mismatches(self, fetch):
        def catalogue(host, parameters):
            if 'list' in parameters:
                return {'search': [{'pageid': 41, 'title': '料理本/トマト料理'
                                    if host.startswith('ja.') else 'Cookbook:Tomato Soup'}]}
            return {'pages': [{'pageid': 41,
                               'title': '料理本/トマト料理' if host.startswith('ja.')
                               else 'Cookbook:Different Dish',
                               'fullurl': 'https://fake.example/wiki/料理本/トマト料理',
                               'revisions': [{'slots': {'main': {'content':
                                   '材料 作り方' if host.startswith('ja.')
                                   else 'Ingredients Procedure'}}}]}]}
        fetch.side_effect = catalogue
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['references'], [])
        self.assertIsNotNone(response.data['message'])

    @patch('recipes.discovery._get_json')
    def test_discovery_excludes_ingredient_and_technique_articles(self, fetch):
        def catalogue(host, parameters):
            japanese = host.startswith('ja.')
            title = '料理本/切る' if japanese else 'Cookbook:Cabbage'
            if 'list' in parameters:
                return {'search': [{'pageid': 41, 'title': title}]}
            return {'pages': [{'pageid': 41, 'title': title,
                               'fullurl': 'https://' + host + '/wiki/' + title,
                               'revisions': [{'slots': {'main': {'content':
                                   '包丁の使い方' if japanese else 'About cabbage'}}}]}]}
        fetch.side_effect = catalogue
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['references'], [])

    @patch('recipes.discovery._get_json')
    def test_discovery_rejects_expired_inventory_without_external_requests(self, fetch):
        self.lot.expiry_date = timezone.localdate() - timedelta(days=1)
        self.lot.save(update_fields=['expiry_date'])
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(response.status_code, 400)
        fetch.assert_not_called()

    @patch('recipes.discovery._get_json', side_effect=DiscoveryUnavailable('offline'))
    @patch('recipes.ai_service._provider', side_effect=ProviderUnavailable('offline'))
    def test_discovery_failure_keeps_approved_recipe_fallback(self, provider, fetch):
        self.client.force_authenticate(user=self.customer)
        references = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(references.status_code, 200)
        self.assertEqual(references.data['references'], [])
        recommendation = self.post(self.recommend_url, self.customer, {})
        self.assertEqual(recommendation.data['mode'], 'stored_fallback')
        self.assertEqual([item['id'] for item in recommendation.data['recipes']],
                         [self.recipe.pk])

    def test_discovery_reviewer_permissions_and_rejects_duplicate_ids(self):
        self.assertEqual(self.client.get(self.discovery_url).status_code, 401)
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get(self.discovery_url).status_code, 403)
        with patch('recipes.discovery._get_json', side_effect=DiscoveryUnavailable('offline')):
            self.client.force_authenticate(user=self.manager)
            self.assertEqual(self.client.get(self.discovery_url).status_code, 200)
            other_url = f'/api/v1/branches/{self.other_branch.pk}/recipes/discoveries'
            self.assertEqual(self.client.get(other_url).status_code, 403)
        self.client.force_authenticate(user=self.customer)
        ids = f'{self.product.pk},{self.product.pk}'
        self.assertEqual(self.client.get(self.discovery_url, {'product_ids': ids}).status_code, 400)
        self.assertEqual(self.client.get(
            self.discovery_url, {'product_ids': f'{self.product.pk},{self.product.pk + 1}'}
        ).status_code, 400)

    @patch('recipes.discovery._get_json', side_effect=DiscoveryUnavailable('offline'))
    def test_discovery_throttle_is_separate_from_ai_ranking(self, fetch):
        self.client.force_authenticate(user=self.customer)
        for _ in range(3):
            self.assertEqual(self.client.get(self.discovery_url).status_code, 200)
        self.assertEqual(self.client.get(self.discovery_url).status_code, 429)
        with patch('recipes.ai_service._provider',
                   return_value={'recipe_ids': [self.recipe.pk]}):
            self.assertEqual(self.post(self.recommend_url, self.customer, {}).status_code, 200)

    def test_referenced_recipe_requires_attribution_before_approval(self):
        draft = Recipe(title='Referenced dish', instructions='Cook safely.',
                       source=Recipe.Source.AI, origin_kind=Recipe.OriginKind.ADAPTED,
                       is_customer_approved=True)
        with self.assertRaises(ModelValidationError):
            draft.full_clean()
        draft.reference_title = 'Cookbook:Referenced Dish'
        draft.reference_url = 'https://en.wikibooks.org/wiki/Cookbook:Referenced_Dish'
        draft.reference_license = 'CC BY-SA 4.0'
        with self.assertRaises(ModelValidationError):
            draft.full_clean()
        draft.original_dish_name = 'Referenced Dish'
        draft.full_clean()

    def tavily_candidate(self):
        return {
            'source_title': 'トマト料理のレシピ',
            'source_url': 'https://recipes.example.org/tomato',
            'source_site': 'recipes.example.org',
            'original_dish_name': 'トマト料理のレシピ',
            'cuisine': None, 'search_product_id': self.product.pk,
            'language': 'ja', 'snippet': '材料と作り方の概要',
        }

    @override_settings(FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key',
                       FOOD_RESCUE_SEARCH_TIMEOUT_SECONDS=8)
    @patch('recipes.tavily_search.urlopen')
    def test_tavily_uses_bounded_basic_search_without_leaking_key(self, network):
        result = MagicMock()
        result.status = 200
        result.read.return_value = json.dumps({'results': []}).encode()
        network.return_value.__enter__.return_value = result
        self.assertEqual(_search_once('トマト レシピ', 'ja'), [])
        request = network.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, 'https://api.tavily.com/search')
        self.assertNotIn('test-search-key', request.full_url)
        self.assertNotIn('test-search-key', request.data.decode())
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-search-key')
        self.assertEqual(payload['search_depth'], 'basic')
        self.assertEqual(payload['max_results'], 4)
        self.assertFalse(payload['include_raw_content'])
        self.assertFalse(payload['include_answer'])
        self.assertFalse(payload['auto_parameters'])
        self.assertTrue(payload['safe_search'])
        self.assertEqual(network.call_args.kwargs['timeout'], 8)

    @override_settings(FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.tavily_search._search_once')
    def test_tavily_prioritizes_near_expiry_and_caches_two_languages(self, search):
        other = ProductMaster.objects.create(chain=self.chain, name='じゃがいも', stock_unit='個')
        self.make_lot(self.branch, other, 'FAR', expiry_date=timezone.localdate() + timedelta(days=20))
        inventory = [
            {'product_id': other.pk, 'name': other.name, 'near_expiry_eligible': False,
             'expiry_date': (timezone.localdate() + timedelta(days=20)).isoformat()},
            {'product_id': self.product.pk, 'name': self.product.name, 'near_expiry_eligible': True,
             'expiry_date': self.lot.expiry_date.isoformat()},
        ]
        search.side_effect = [
            [{'title': 'トマト料理のレシピ', 'url': 'https://recipes.example.org/ja/tomato',
              'content': '作り方'}],
            [{'title': 'Italian tomato recipe', 'url': 'https://recipes.example.org/en/tomato',
              'content': 'Ingredients and instructions'}],
        ]
        first = search_candidates(self.branch.pk, inventory)
        second = search_candidates(self.branch.pk, inventory)
        self.assertEqual(first, second)
        self.assertEqual(search.call_count, 2)
        self.assertEqual([item['language'] for item in first], ['ja', 'en'])
        self.assertTrue(all(item['search_product_id'] == self.product.pk for item in first))
        self.assertIn('トマト', search.call_args_list[0].args[0])

    @override_settings(FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.tavily_search._search_once')
    def test_tavily_keeps_japanese_results_when_english_search_fails(self, search):
        search.side_effect = [
            [{'title': 'トマト料理のレシピ', 'url': 'https://recipes.example.org/ja/tomato',
              'content': '作り方'}],
            SearchUnavailable('offline'),
        ]
        inventory = [{'product_id': self.product.pk, 'name': 'トマト',
                      'near_expiry_eligible': True,
                      'expiry_date': self.lot.expiry_date.isoformat()}]
        result = search_candidates(self.branch.pk, inventory)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['language'], 'ja')
        self.assertEqual(search_candidates(self.branch.pk, inventory), result)
        self.assertEqual(search.call_count, 2)

    @override_settings(FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.tavily_search._search_once')
    @patch('recipes.discovery._get_json')
    def test_tavily_discovery_and_wikibooks_fallback(self, wikibooks, search):
        search.side_effect = [
            [{'title': 'トマト料理のレシピ', 'url': 'https://recipes.example.org/ja/tomato',
              'content': '作り方'}],
            [{'title': 'Italian tomato recipe', 'url': 'https://recipes.example.org/en/tomato',
              'content': 'Ingredients and instructions'}],
        ]
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['references']), 2)
        self.assertNotIn('snippet', response.data['references'][0])
        wikibooks.assert_not_called()
        cache.clear()
        search.reset_mock(side_effect=True)
        search.side_effect = SearchUnavailable('offline')
        wikibooks.return_value = {'search': []}
        fallback = self.client.get(self.discovery_url, {'product_ids': str(self.product.pk)})
        self.assertEqual(fallback.status_code, 200)
        self.assertEqual(fallback.data['references'], [])
        self.assertEqual(search.call_count, 1)
        self.assertTrue(wikibooks.called)

    @override_settings(FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.tavily_search._search_once')
    def test_tavily_rejects_private_or_non_recipe_results(self, search):
        search.side_effect = [
            [{'title': 'トマト料理', 'url': 'https://127.0.0.1/private',
              'content': '作り方'},
             {'title': 'トマトの歴史', 'url': 'https://recipes.example.org/history',
              'content': '植物の歴史'}],
            [],
        ]
        inventory = [{'product_id': self.product.pk, 'name': 'トマト',
                      'near_expiry_eligible': True,
                      'expiry_date': self.lot.expiry_date.isoformat()}]
        self.assertEqual(search_candidates(self.branch.pk, inventory), [])

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key',
                       FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.ai_service.search_candidates')
    @patch('recipes.ai_service._provider')
    def test_sourced_draft_is_private_and_uses_server_attribution(self, provider, search):
        search.return_value = [self.tavily_candidate()]
        provider.return_value = {**self.draft_payload(), 'source_index': 0}
        response = self.post(self.draft_url, self.manager,
                             {'product_ids': [self.product.pk]})
        self.assertEqual(response.status_code, 201)
        recipe = Recipe.objects.get(pk=response.data['id'])
        self.assertEqual(recipe.origin_kind, Recipe.OriginKind.ADAPTED)
        self.assertEqual(recipe.reference_url, search.return_value[0]['source_url'])
        self.assertEqual(recipe.original_dish_name, search.return_value[0]['source_title'])
        self.assertIsNone(recipe.reference_license)
        self.assertFalse(recipe.is_customer_approved)
        self.assertEqual(recipe.ingredients.get().product_id, self.product.pk)
        self.assertEqual(recipe.steps.count(), 1)
        self.assertEqual(self.client.get(f'/api/v1/recipes/{recipe.pk}').status_code, 404)
        self.assertEqual(provider.call_args.args[0], 'sourced_draft')
        self.assertNotIn('test-search-key', str(provider.call_args))

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key',
                       FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.ai_service.search_candidates')
    @patch('recipes.ai_service._provider')
    def test_sourced_draft_requires_japanese_and_current_inventory(self, provider, search):
        search.return_value = [self.tavily_candidate()]
        english = {**self.draft_payload(), 'source_index': 0,
                   'title': 'Tomato soup', 'instructions': 'Cook the tomato.'}
        provider.return_value = english
        baseline = Recipe.objects.count()
        self.assertEqual(self.post(self.draft_url, self.manager,
                                   {'product_ids': [self.product.pk]}).status_code, 503)
        self.assertEqual(Recipe.objects.count(), baseline)
        self.lot.expiry_date = timezone.localdate() - timedelta(days=1)
        self.lot.save(update_fields=['expiry_date'])
        provider.reset_mock()
        search.reset_mock()
        self.assertEqual(self.post(self.draft_url, self.manager,
                                   {'product_ids': [self.product.pk]}).status_code, 400)
        search.assert_not_called()
        provider.assert_not_called()

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key',
                       FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.ai_service.search_candidates')
    @patch('recipes.ai_service._provider')
    def test_invalid_source_selection_and_ai_index_do_not_persist(self, provider, search):
        search.return_value = [self.tavily_candidate()]
        baseline = Recipe.objects.count()
        response = self.post(self.draft_url, self.manager, {
            'product_ids': [self.product.pk],
            'source_url': 'https://other.example.org/unverified',
        })
        self.assertEqual(response.status_code, 400)
        provider.assert_not_called()
        provider.return_value = {**self.draft_payload(), 'source_index': 7}
        response = self.post(self.draft_url, self.manager,
                             {'product_ids': [self.product.pk]})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(Recipe.objects.count(), baseline)

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key',
                       FOOD_RESCUE_SEARCH_PROVIDER='tavily',
                       FOOD_RESCUE_SEARCH_API_KEY='test-search-key')
    @patch('recipes.ai_service.search_candidates', side_effect=SearchUnavailable('offline'))
    @patch('recipes.ai_service._provider')
    def test_search_failure_keeps_private_original_draft_path(self, provider, search):
        provider.return_value = self.draft_payload()
        response = self.post(self.draft_url, self.manager,
                             {'product_ids': [self.product.pk]})
        self.assertEqual(response.status_code, 201)
        recipe = Recipe.objects.get(pk=response.data['id'])
        self.assertEqual(recipe.origin_kind, Recipe.OriginKind.AI_ORIGINAL)
        self.assertIsNone(recipe.reference_url)
        self.assertEqual(provider.call_args.args[0], 'draft')

    @override_settings(FOOD_RESCUE_AI_PROVIDER='gemini',
                       FOOD_RESCUE_AI_MODEL='gemini-3.5-flash-lite',
                       FOOD_RESCUE_AI_API_KEY='test-gemini-key')
    @patch('recipes.ai_service.urlopen')
    def test_sourced_gemini_schema_uses_only_bounded_candidates(self, network):
        result = MagicMock()
        result.status = 200
        result.read.return_value = json.dumps({
            'candidates': [{'finishReason': 'STOP',
                            'content': {'parts': [{'text': '{"source_index":0}'}]}}],
        }).encode()
        network.return_value.__enter__.return_value = result
        source = [{'source_index': 0, 'title': 'トマト料理のレシピ',
                   'url': 'https://recipes.example.org/tomato',
                   'excerpt': '材料と作り方の概要'}]
        self.assertEqual(_provider('sourced_draft', [{'product_id': self.product.pk}],
                                   sources=source), {'source_index': 0})
        body = json.loads(network.call_args.args[0].data)
        schema = body['generationConfig']['responseJsonSchema']
        self.assertIn('source_index', schema['required'])
        self.assertEqual(body['generationConfig']['maxOutputTokens'], 1400)
        self.assertNotIn('test-gemini-key', network.call_args.args[0].data.decode())
        self.assertIn('トマト料理のレシピ', network.call_args.args[0].data.decode())
