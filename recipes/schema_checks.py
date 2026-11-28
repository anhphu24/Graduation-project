from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from catalog.models import ProductMaster, StoreLot
from stores.models import Branch, Chain

from .models import Recipe, RecipeIngredient, RecipeSet, RecipeSetItem


class RecipeSetTests(TestCase):
    def test_inactive_customer_cannot_create_set(self):
        chain = Chain.objects.create(name='Inactive Test')
        branch = Branch.objects.create(chain=chain, name='A', address='A', store_code='TEST-A', partner_type='test')
        recipe = Recipe.objects.create(title='Soup', instructions='Boil', source=Recipe.Source.AI)
        customer = get_user_model().objects.create_user(username='inactive_recipe_customer', is_active=False)
        with self.assertRaises(ValidationError):
            RecipeSet.objects.create(customer=customer, branch=branch, recipe=recipe)

    def test_only_selected_branch_lots_can_join_set(self):
        chain = Chain.objects.create(name='Example')
        branch = Branch.objects.create(chain=chain, name='A', address='A', store_code='TEST-A', partner_type='test')
        other = Branch.objects.create(chain=chain, name='B', address='B', store_code='TEST-B', partner_type='test')
        product = ProductMaster.objects.create(chain=chain, name='Cabbage', stock_unit='piece')
        recipe = Recipe.objects.create(title='Soup', instructions='Boil', source=Recipe.Source.AI)
        with self.assertRaises(ValidationError):
            RecipeIngredient.objects.create(recipe=recipe, product=product, quantity_label='1')
        RecipeIngredient.objects.create(recipe=recipe, product=product, quantity_label='1', ingredient_role='test')
        customer = get_user_model().objects.create_user(username='recipe_customer', password='test-only')
        recipe_set = RecipeSet.objects.create(customer=customer, branch=branch, recipe=recipe)
        kwargs = {'product': product, 'quantity': 3, 'regular_price': Decimal('200'),
                  'sale_price': Decimal('100'), 'expiry_date': timezone.localdate() + timedelta(days=1),
                  'date_kind': StoreLot.DateKind.BEST_BEFORE}
        local_lot = StoreLot.objects.create(branch=branch, lot_code='A1', **kwargs)
        foreign_lot = StoreLot.objects.create(branch=other, lot_code='B1', **kwargs)
        with self.assertRaises(ValidationError):
            RecipeSetItem.objects.create(recipe_set=recipe_set, lot=local_lot)
        snapshots = {'product_name_snapshot': product.name, 'regular_price_snapshot': Decimal('200'),
                     'sale_price_snapshot': Decimal('100')}
        RecipeSetItem.objects.create(recipe_set=recipe_set, lot=local_lot, **snapshots)
        with self.assertRaises(ValidationError):
            RecipeSetItem.objects.create(recipe_set=recipe_set, lot=foreign_lot, **snapshots)
