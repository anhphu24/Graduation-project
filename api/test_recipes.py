"""Recipe discovery and bookmark checks on the isolated PostgreSQL test database."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from accounts.models import Profile
from catalog.models import ProductMaster, StoreLot
from recipes.models import Recipe, RecipeIngredient, SavedRecipe
from stores.models import Branch, Chain

from .recipe_views import (
    PublicRecipeDetailView, PublicRecipeListView, PublicRecipePreviewView,
    SavedRecipeDetailView, SavedRecipeListView,
)


class RecipeApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        users = get_user_model()
        self.customer = users.objects.create_user(username='recipe-customer')
        self.other = users.objects.create_user(username='recipe-other')
        self.shop = users.objects.create_user(username='recipe-shop')
        Profile.objects.create(user=self.customer, role='customer')
        Profile.objects.create(user=self.other, role='customer')
        Profile.objects.create(user=self.shop, role='shop')
        self.chain = Chain.objects.create(name='Recipe chain')
        self.other_chain = Chain.objects.create(name='Other recipe chain')
        self.branch = Branch.objects.create(chain=self.chain, name='Recipe branch', address='Tokyo',
                                            store_code='RECIPE-1', partner_type='supermarket')
        self.other_branch = Branch.objects.create(chain=self.other_chain, name='Other branch',
                                                  address='Osaka', store_code='RECIPE-2',
                                                  partner_type='supermarket')
        self.product = ProductMaster.objects.create(chain=self.chain, name='トマト', stock_unit='個')
        self.recipe = self.make_recipe('トマト料理', Recipe.Source.EDITORIAL, approved=True)
        self.lot = self.make_lot(self.branch, self.product, 'RECIPE-LOT')

    def make_recipe(self, title, source, *, approved):
        recipe = Recipe.objects.create(title=title, instructions='炒める', source=source,
                                       is_customer_approved=approved)
        RecipeIngredient.objects.create(recipe=recipe, product=self.product,
                                        ingredient_role='main', quantity_label='1個')
        return recipe

    def make_lot(self, branch, product, code, **changes):
        data = {
            'branch': branch, 'product': product, 'lot_code': code, 'quantity': 3,
            'regular_price': Decimal('250.00'), 'sale_price': Decimal('180.00'),
            'expiry_date': timezone.localdate() + timedelta(days=1),
            'date_kind': StoreLot.DateKind.BEST_BEFORE,
        }
        data.update(changes)
        return StoreLot.objects.create(**data)

    def call(self, view, method, path, *, user=None, data=None, kwargs=None):
        request = getattr(self.factory, method)(path, data or {}, format='json')
        if user is not None:
            force_authenticate(request, user=user)
        return view.as_view()(request, **(kwargs or {}))

    def test_list_requires_approval_completeness_and_branch_stock(self):
        approved_ai = self.make_recipe('AIトマト', Recipe.Source.AI, approved=True)
        self.make_recipe('未確認のAI', Recipe.Source.AI, approved=False)
        incomplete = self.make_recipe('説明なし', Recipe.Source.EDITORIAL, approved=True)
        incomplete.instructions = ''
        incomplete.save(update_fields=['instructions'])
        response = self.call(PublicRecipeListView, 'get', f'/api/v1/branches/{self.branch.pk}/recipes',
                             kwargs={'branch_id': self.branch.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual({r['id'] for r in response.data['results']}, {self.recipe.pk, approved_ai.pk})
        self.assertEqual(self.call(PublicRecipeListView, 'get',
                                   f'/api/v1/branches/{self.other_branch.pk}/recipes',
                                   kwargs={'branch_id': self.other_branch.pk}).data['count'], 0)
        filtered = self.call(PublicRecipeListView, 'get',
                             f'/api/v1/branches/{self.branch.pk}/recipes?source=ai',
                             kwargs={'branch_id': self.branch.pk})
        self.assertEqual([r['id'] for r in filtered.data['results']], [approved_ai.pk])

    def test_detail_uses_same_publication_policy(self):
        self.recipe.image_storage_key = 'private/recipe-photo.jpg'
        self.recipe.save(update_fields=['image_storage_key'])
        public = self.call(PublicRecipeDetailView, 'get', '/api/v1/recipes/1',
                           kwargs={'recipe_id': self.recipe.pk})
        self.assertEqual(public.status_code, 200)
        self.assertNotIn('image_storage_key', public.data)
        hidden = self.make_recipe('未確認', Recipe.Source.AI, approved=False)
        self.assertEqual(self.call(PublicRecipeDetailView, 'get', '/api/v1/recipes/2',
                                   kwargs={'recipe_id': hidden.pk}).status_code, 404)
        self.assertEqual(self.call(PublicRecipeListView, 'get',
                                   f'/api/v1/branches/{self.branch.pk}/recipes?source=unknown',
                                   kwargs={'branch_id': self.branch.pk}).status_code, 400)

    def test_list_requires_every_mandatory_ingredient_available(self):
        second = ProductMaster.objects.create(chain=self.chain, name='豆腐', stock_unit='個')
        RecipeIngredient.objects.create(recipe=self.recipe, product=second,
                                        ingredient_role='main', required=True)
        path = f'/api/v1/branches/{self.branch.pk}/recipes'
        self.assertEqual(self.call(PublicRecipeListView, 'get', path,
                                   kwargs={'branch_id': self.branch.pk}).data['count'], 0)
        self.make_lot(self.branch, second, 'SECOND')
        self.assertEqual(self.call(PublicRecipeListView, 'get', path,
                                   kwargs={'branch_id': self.branch.pk}).data['count'], 1)

    def test_preview_contains_only_current_branch_lots_and_no_exact_stock(self):
        optional = ProductMaster.objects.create(chain=self.chain, name='お好み豆腐', stock_unit='個')
        RecipeIngredient.objects.create(recipe=self.recipe, product=optional,
                                        ingredient_role='optional', required=False)
        self.make_lot(self.branch, self.product, 'EMPTY', quantity=0)
        self.make_lot(self.branch, self.product, 'EXPIRED',
                      expiry_date=timezone.localdate() - timedelta(days=1))
        self.make_lot(self.other_branch, ProductMaster.objects.create(
            chain=self.other_chain, name='他のトマト', stock_unit='個'), 'OTHER')
        response = self.call(PublicRecipePreviewView, 'get', '/api/v1/branches/1/recipes/1/preview',
                             kwargs={'branch_id': self.branch.pk, 'recipe_id': self.recipe.pk})
        self.assertEqual(response.status_code, 200)
        lots = response.data['ingredients'][0]['candidate_lots']
        self.assertEqual([lot['id'] for lot in lots], [self.lot.pk])
        self.assertNotIn('quantity', lots[0])
        self.assertNotIn('lot_code', lots[0])
        self.assertEqual(response.data['ingredients'][1]['candidate_lots'], [])
        other_response = self.call(PublicRecipePreviewView, 'get', '/api/v1/branches/2/recipes/1/preview',
                                   kwargs={'branch_id': self.other_branch.pk,
                                           'recipe_id': self.recipe.pk})
        self.assertEqual(other_response.status_code, 409)

    def test_saved_recipes_are_customer_owned_and_duplicate_safe(self):
        path = '/api/v1/me/saved-recipes'
        first = self.call(SavedRecipeListView, 'post', path, user=self.customer,
                          data={'recipe_id': self.recipe.pk})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(self.call(SavedRecipeListView, 'post', path, user=self.customer,
                                   data={'recipe_id': self.recipe.pk}).status_code, 409)
        self.assertEqual(self.call(SavedRecipeListView, 'get', path, user=self.customer).data['count'], 1)
        self.assertEqual(self.call(SavedRecipeListView, 'get', path, user=self.other).data['count'], 0)
        self.assertEqual(self.call(SavedRecipeDetailView, 'delete', path + '/1', user=self.other,
                                   kwargs={'recipe_id': self.recipe.pk}).status_code, 404)
        self.assertEqual(self.call(SavedRecipeDetailView, 'delete', path + '/1', user=self.customer,
                                   kwargs={'recipe_id': self.recipe.pk}).status_code, 204)
        self.assertFalse(SavedRecipe.objects.exists())

    def test_bookmark_rejects_unapproved_recipe_staff_and_injected_fields(self):
        hidden = self.make_recipe('未確認', Recipe.Source.AI, approved=False)
        path = '/api/v1/me/saved-recipes'
        self.assertEqual(self.call(SavedRecipeListView, 'post', path, user=self.customer,
                                   data={'recipe_id': hidden.pk}).status_code, 404)
        self.assertEqual(self.call(SavedRecipeListView, 'post', path, user=self.customer,
                                   data={'recipe_id': self.recipe.pk, 'customer_id': self.other.pk}).status_code,
                         400)
        self.assertEqual(self.call(SavedRecipeListView, 'post', path, user=self.shop,
                                   data={'recipe_id': self.recipe.pk}).status_code, 403)
        self.assertEqual(self.call(SavedRecipeListView, 'get', path).status_code, 401)
        self.assertFalse(SavedRecipe.objects.exists())

    def test_saved_recipe_disappears_if_public_approval_is_revoked(self):
        SavedRecipe.objects.create(customer=self.customer, recipe=self.recipe)
        self.recipe.is_customer_approved = False
        self.recipe.save(update_fields=['is_customer_approved'])
        response = self.call(SavedRecipeListView, 'get', '/api/v1/me/saved-recipes',
                             user=self.customer)
        self.assertEqual(response.data['count'], 0)
        self.assertEqual(self.call(SavedRecipeDetailView, 'delete',
                                   f'/api/v1/me/saved-recipes/{self.recipe.pk}',
                                   user=self.customer,
                                   kwargs={'recipe_id': self.recipe.pk}).status_code, 204)

    def test_registered_urls_dispatch_recipe_and_bookmark_operations(self):
        client = APIClient()
        prefix = f'/api/v1/branches/{self.branch.pk}/recipes'
        self.assertEqual(client.get(prefix).status_code, 200)
        self.assertEqual(client.get(f'/api/v1/recipes/{self.recipe.pk}').status_code, 200)
        self.assertEqual(client.get(f'{prefix}/{self.recipe.pk}/preview').status_code, 200)
        client.force_authenticate(user=self.customer)
        self.assertEqual(client.post('/api/v1/me/saved-recipes',
                                     {'recipe_id': self.recipe.pk}, format='json').status_code, 201)
        self.assertEqual(client.get('/api/v1/me/saved-recipes').status_code, 200)
        self.assertEqual(client.delete(f'/api/v1/me/saved-recipes/{self.recipe.pk}').status_code, 204)
