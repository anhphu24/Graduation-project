from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from stores.models import Branch, Chain

from .models import ProductImage, ProductMaster, StoreLot
from .management.commands.seed_phase2 import Command as SeedCommand, DEMO_RECIPES, SECOND_CHAIN_RECIPES
from coupons.models import CouponRedemption, CouponTargetProduct, CouponTemplate, CustomerCoupon, RedemptionItem
from recipes.models import RecipeSet, RecipeSetItem, RecipeStep, SavedRecipe


class CatalogSchemaTests(TestCase):
    def setUp(self):
        self.chain = Chain.objects.create(name='Fictional Chain')
        self.branch = Branch.objects.create(chain=self.chain, name='A', address='A address', store_code='TEST-A', partner_type='test')
        self.other_branch = Branch.objects.create(chain=self.chain, name='B', address='B address', store_code='TEST-B', partner_type='test')

    def test_optional_jan_and_chain_uniqueness(self):
        ProductMaster.objects.create(chain=self.chain, name='manual one', stock_unit='piece')
        ProductMaster.objects.create(chain=self.chain, name='manual two', stock_unit='piece')
        ProductMaster.objects.create(chain=self.chain, name='jan one', jan='12345678', stock_unit='piece')
        with self.assertRaises(ValidationError):
            ProductMaster.objects.create(chain=self.chain, name='duplicate', jan='12345678', stock_unit='piece')
        with self.assertRaises(ValidationError):
            ProductMaster.objects.create(chain=self.chain, name='invalid', jan='1234567A', stock_unit='piece')
        other = Chain.objects.create(name='Another Chain')
        ProductMaster.objects.create(chain=other, name='same JAN at other chain', jan='12345678', stock_unit='piece')

    def test_images_and_branch_lots(self):
        product = ProductMaster.objects.create(chain=self.chain, name='Tomato', stock_unit='piece')
        image = ProductImage.objects.create(product=product, storage_key='demo/tomato.jpg', content_type='image/jpeg')
        self.assertEqual(image.storage_key, 'demo/tomato.jpg')
        kwargs = {'product': product, 'lot_code': 'L1', 'quantity': 2,
                  'regular_price': Decimal('200'), 'sale_price': Decimal('150'),
                  'expiry_date': timezone.localdate() + timedelta(days=1), 'date_kind': StoreLot.DateKind.USE_BY}
        StoreLot.objects.create(branch=self.branch, **kwargs)
        StoreLot.objects.create(branch=self.other_branch, **kwargs)
        self.assertEqual(StoreLot.objects.filter(branch=self.branch).count(), 1)
        self.assertEqual(StoreLot.objects.filter(branch=self.other_branch).count(), 1)
        foreign_chain = Chain.objects.create(name='Foreign Chain')
        foreign_product = ProductMaster.objects.create(chain=foreign_chain, name='Foreign Product', stock_unit='piece')
        with self.assertRaises(ValidationError):
            StoreLot.objects.create(branch=self.branch, product=foreign_product, lot_code='L2',
                                    quantity=1, regular_price=Decimal('100'), sale_price=Decimal('90'),
                                    expiry_date=timezone.localdate(), date_kind=StoreLot.DateKind.USE_BY)

    def test_sale_price_cannot_exceed_regular_price(self):
        product = ProductMaster.objects.create(chain=self.chain, name='Tofu', stock_unit='piece')
        with self.assertRaises(ValidationError):
            StoreLot.objects.create(branch=self.branch, product=product, lot_code='bad', quantity=1,
                                    regular_price=Decimal('100'), sale_price=Decimal('101'),
                                    expiry_date=timezone.localdate(), date_kind=StoreLot.DateKind.USE_BY)


class SeedConsistencyTests(TestCase):
    def test_seed_is_consistent_and_idempotent(self):
        command = SeedCommand()
        command.seed()
        command.seed()
        chains = Chain.objects.filter(name__in=('青空マート（架空）', 'みどり食品館（架空）'))
        branches = Branch.objects.filter(chain__in=chains)
        customer = get_user_model().objects.get(username='demo_customer_phase2')
        recipe_titles = ['トマトと豆腐のサラダ（架空）'] + [
            f'{title}（架空）' for title, _ in (*DEMO_RECIPES, *SECOND_CHAIN_RECIPES)
        ]
        self.assertEqual(chains.count(), 2)
        self.assertEqual(branches.count(), 3)
        self.assertEqual(ProductMaster.objects.filter(chain__in=chains).count(), 40)
        self.assertGreaterEqual(StoreLot.objects.filter(branch__in=branches).count(), 72)
        self.assertEqual(RecipeSet.objects.filter(customer=customer).count(), 1)
        self.assertEqual(RecipeSetItem.objects.filter(recipe_set__customer=customer).count(), 2)
        self.assertEqual(CouponTemplate.objects.filter(branch__in=branches).count(), 8)
        self.assertEqual(CouponTargetProduct.objects.filter(template__branch__in=branches).count(), 20)
        self.assertEqual(CustomerCoupon.objects.filter(customer=customer).count(), 1)
        self.assertEqual(CouponRedemption.objects.filter(coupon__customer=customer).count(), 1)
        self.assertEqual(RedemptionItem.objects.filter(redemption__coupon__customer=customer).count(), 2)
        self.assertEqual(RecipeStep.objects.filter(recipe__title__in=recipe_titles).count(), 37)
        self.assertEqual(SavedRecipe.objects.filter(customer=customer).count(), 1)
        self.assertEqual(
            get_user_model().objects.get(username='demo_customer_phase2').email,
            'demo.customer@example.test',
        )
        for item in RecipeSetItem.objects.select_related('recipe_set', 'lot'):
            self.assertEqual(item.recipe_set.branch_id, item.lot.branch_id)

    def test_seed_command_rejects_sqlite_target(self):
        with self.assertRaises(CommandError):
            call_command('seed_phase2')

    def test_seed_does_not_replace_existing_account_credentials_or_email(self):
        customer = get_user_model().objects.create_user(
            username='demo_customer_phase2', email='', password='existing-test-password'
        )
        original_hash = customer.password
        SeedCommand().seed()
        customer.refresh_from_db()
        self.assertEqual(customer.email, '')
        self.assertEqual(customer.password, original_hash)
