"""R4/R5 tests run against the configured isolated PostgreSQL test database."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from accounts.models import Profile
from catalog.models import ProductMaster, StoreLot
from recipes.models import Recipe, RecipeIngredient, RecipeSet, RecipeSetItem
from stores.models import Branch, Chain

from .recipe_set_views import RecipeSetCreateView, RecipeSetDetailView


class RecipeSetApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.customer = get_user_model().objects.create_user(username='set-customer')
        Profile.objects.create(user=self.customer, role='customer')
        self.other_customer = get_user_model().objects.create_user(username='other-set-customer')
        Profile.objects.create(user=self.other_customer, role='customer')
        self.chain = Chain.objects.create(name='Recipe Set Chain')
        self.branch = Branch.objects.create(
            chain=self.chain, name='Main', address='Tokyo', store_code='SET-MAIN', partner_type='test',
        )
        self.other_branch = Branch.objects.create(
            chain=self.chain, name='Other', address='Tokyo', store_code='SET-OTHER', partner_type='test',
        )
        self.product = ProductMaster.objects.create(chain=self.chain, name='Carrot', stock_unit='piece')
        self.recipe = Recipe.objects.create(title='Soup', instructions='Cook', source=Recipe.Source.EDITORIAL,
                                            is_customer_approved=True)
        RecipeIngredient.objects.create(recipe=self.recipe, product=self.product, ingredient_role='main')
        self.lot = self.make_lot(self.branch, self.product, 'SET-LOT')

    def make_lot(self, branch, product, code):
        return StoreLot.objects.create(
            branch=branch, product=product, lot_code=code, quantity=5,
            regular_price=Decimal('200.00'), sale_price=Decimal('150.00'),
            expiry_date=timezone.localdate() + timedelta(days=1),
            date_kind=StoreLot.DateKind.BEST_BEFORE,
        )

    def create_request(self, *, user=None, items=None, branch_id=None):
        payload = {
            'branch_id': branch_id or self.branch.pk,
            'recipe_id': self.recipe.pk,
            'items': items if items is not None else [{'lot_id': self.lot.pk, 'quantity': 2}],
        }
        request = self.factory.post('/api/v1/me/recipe-sets', payload, format='json')
        force_authenticate(request, user=user or self.customer)
        return RecipeSetCreateView.as_view()(request)

    def test_create_preserves_inventory_and_records_price_snapshots(self):
        response = self.create_request()
        self.assertEqual(response.status_code, 201)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 5)
        self.assertEqual(RecipeSet.objects.count(), 1)
        item = RecipeSetItem.objects.get()
        self.assertEqual(item.product_name_snapshot, self.product.name)
        self.assertEqual(item.sale_price_snapshot, Decimal('150.00'))
        self.assertEqual(item.quantity, 2)
        self.assertEqual(response.data['customer_id'], self.customer.pk)

    def test_unapproved_recipe_cannot_be_used_through_direct_id(self):
        self.recipe.is_customer_approved = False
        self.recipe.save(update_fields=['is_customer_approved'])
        self.assertEqual(self.create_request().status_code, 404)
        self.assertFalse(RecipeSet.objects.exists())

    def test_missing_required_recipe_ingredient_cannot_create_set(self):
        missing = ProductMaster.objects.create(chain=self.chain, name='Onion', stock_unit='piece')
        RecipeIngredient.objects.create(recipe=self.recipe, product=missing, required=True,
                                        ingredient_role='main')
        self.assertEqual(self.create_request().status_code, 400)
        self.assertFalse(RecipeSet.objects.exists())

    def test_customer_cannot_read_the_internal_shelf_snapshot(self):
        self.lot.shelf_location = 'Internal aisle A'
        self.lot.save(update_fields=['shelf_location'])
        created = self.create_request()
        self.assertEqual(created.status_code, 201)
        item = RecipeSetItem.objects.get(recipe_set_id=created.data['id'])
        self.assertEqual(item.shelf_location_snapshot, self.lot.shelf_location)
        self.assertIsNone(created.data['items'][0]['shelf_location_snapshot'])

        request = self.factory.get(f'/api/v1/me/recipe-sets/{item.recipe_set_id}')
        force_authenticate(request, user=self.customer)
        response = RecipeSetDetailView.as_view()(request, id=item.recipe_set_id)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['items'][0]['shelf_location_snapshot'])

    def test_detail_is_owned_and_does_not_expose_other_customers_set(self):
        recipe_set_id = self.create_request().data['id']
        request = self.factory.get(f'/api/v1/me/recipe-sets/{recipe_set_id}')
        force_authenticate(request, user=self.customer)
        self.assertEqual(RecipeSetDetailView.as_view()(request, id=recipe_set_id).status_code, 200)
        request = self.factory.get(f'/api/v1/me/recipe-sets/{recipe_set_id}')
        force_authenticate(request, user=self.other_customer)
        self.assertEqual(RecipeSetDetailView.as_view()(request, id=recipe_set_id).status_code, 404)

    def test_rejects_other_branch_and_non_recipe_product_without_partial_set(self):
        other_lot = self.make_lot(self.other_branch, self.product, 'SET-OTHER-LOT')
        self.assertEqual(self.create_request(items=[{'lot_id': other_lot.pk, 'quantity': 1}]).status_code, 400)
        unrelated = ProductMaster.objects.create(chain=self.chain, name='Tomato', stock_unit='piece')
        unrelated_lot = self.make_lot(self.branch, unrelated, 'SET-UNRELATED')
        self.assertEqual(self.create_request(items=[{'lot_id': unrelated_lot.pk, 'quantity': 1}]).status_code, 400)
        self.assertFalse(RecipeSet.objects.exists())

    def test_rejects_unavailable_quantities_and_duplicate_lots(self):
        self.assertEqual(self.create_request(items=[{'lot_id': self.lot.pk, 'quantity': 6}]).status_code, 400)
        self.assertEqual(self.create_request(items=[{'lot_id': self.lot.pk, 'quantity': 0}]).status_code, 400)
        self.assertEqual(self.create_request(items=[
            {'lot_id': self.lot.pk, 'quantity': 1}, {'lot_id': self.lot.pk, 'quantity': 1},
        ]).status_code, 400)
        self.assertFalse(RecipeSet.objects.exists())

    def test_rejects_expired_lot_and_client_supplied_snapshot(self):
        self.lot.expiry_date = timezone.localdate() - timedelta(days=1)
        self.lot.save(update_fields=['expiry_date'])
        self.assertEqual(self.create_request().status_code, 400)
        self.assertFalse(RecipeSet.objects.exists())
        self.lot.expiry_date = timezone.localdate() + timedelta(days=1)
        self.lot.save(update_fields=['expiry_date'])
        response = self.create_request(items=[{
            'lot_id': self.lot.pk, 'quantity': 1, 'sale_price_snapshot': '0.00',
        }])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(RecipeSet.objects.exists())

    def test_invalid_second_item_does_not_save_partial_recipe_set(self):
        response = self.create_request(items=[
            {'lot_id': self.lot.pk, 'quantity': 1}, {'lot_id': 999999, 'quantity': 1},
        ])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(RecipeSet.objects.exists())
        self.assertFalse(RecipeSetItem.objects.exists())

    def test_rejects_staff_and_inactive_customer(self):
        staff = get_user_model().objects.create_user(username='set-staff')
        Profile.objects.create(user=staff, role='shop')
        self.assertEqual(self.create_request(user=staff).status_code, 403)
        self.customer.is_active = False
        self.customer.save(update_fields=['is_active'])
        self.assertEqual(self.create_request().status_code, 403)
        self.assertFalse(RecipeSet.objects.exists())
