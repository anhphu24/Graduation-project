from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from stores.models import Branch, Chain

from .models import ProductImage, ProductMaster, StoreLot
from .management.commands.seed_phase2 import Command as SeedCommand
from coupons.models import CouponTemplate
from recipes.models import RecipeSet, RecipeSetItem


class CatalogSchemaTests(TestCase):
    def setUp(self):
        self.chain = Chain.objects.create(name='Fictional Chain')
        self.branch = Branch.objects.create(chain=self.chain, name='A', address='A address')
        self.other_branch = Branch.objects.create(chain=self.chain, name='B', address='B address')

    def test_optional_jan_and_chain_uniqueness(self):
        ProductMaster.objects.create(chain=self.chain, name='manual one')
        ProductMaster.objects.create(chain=self.chain, name='manual two')
        ProductMaster.objects.create(chain=self.chain, name='jan one', jan='12345678')
        with self.assertRaises(ValidationError):
            ProductMaster.objects.create(chain=self.chain, name='duplicate', jan='12345678')
        with self.assertRaises(ValidationError):
            ProductMaster.objects.create(chain=self.chain, name='invalid', jan='1234567A')
        other = Chain.objects.create(name='Another Chain')
        ProductMaster.objects.create(chain=other, name='same JAN at other chain', jan='12345678')

    def test_images_and_branch_lots(self):
        product = ProductMaster.objects.create(chain=self.chain, name='Tomato')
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
        foreign_product = ProductMaster.objects.create(chain=foreign_chain, name='Foreign Product')
        with self.assertRaises(ValidationError):
            StoreLot.objects.create(branch=self.branch, product=foreign_product, lot_code='L2',
                                    quantity=1, regular_price=Decimal('100'), sale_price=Decimal('90'),
                                    expiry_date=timezone.localdate(), date_kind=StoreLot.DateKind.USE_BY)

    def test_sale_price_cannot_exceed_regular_price(self):
        product = ProductMaster.objects.create(chain=self.chain, name='Tofu')
        with self.assertRaises(ValidationError):
            StoreLot.objects.create(branch=self.branch, product=product, lot_code='bad', quantity=1,
                                    regular_price=Decimal('100'), sale_price=Decimal('101'),
                                    expiry_date=timezone.localdate(), date_kind=StoreLot.DateKind.USE_BY)


class SeedConsistencyTests(TestCase):
    def test_seed_is_consistent_and_idempotent(self):
        command = SeedCommand()
        command.seed()
        command.seed()
        self.assertEqual(Chain.objects.count(), 1)
        self.assertEqual(Branch.objects.count(), 2)
        self.assertEqual(ProductMaster.objects.count(), 3)
        self.assertEqual(StoreLot.objects.count(), 6)
        self.assertEqual(RecipeSet.objects.count(), 1)
        self.assertEqual(RecipeSetItem.objects.count(), 2)
        self.assertEqual(CouponTemplate.objects.count(), 1)
        for item in RecipeSetItem.objects.select_related('recipe_set', 'lot'):
            self.assertEqual(item.recipe_set.branch_id, item.lot.branch_id)

    def test_seed_command_rejects_sqlite_target(self):
        with self.assertRaises(CommandError):
            call_command('seed_phase2')
