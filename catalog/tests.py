"""Database checks for product measurements and store inventory."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from stores.models import Branch, Chain

from .models import ProductMaster, StoreLot


class CatalogSchemaTests(TestCase):
    def test_new_product_requires_stock_unit(self):
        chain = Chain.objects.create(name='Chain')
        with self.assertRaises(ValidationError):
            ProductMaster.objects.create(chain=chain, name='Tomato')

    def test_weight_and_stock_quantity_cannot_be_negative_in_database(self):
        chain = Chain.objects.create(name='Chain')
        branch = Branch.objects.create(chain=chain, name='A', address='A', store_code='TEST-A', partner_type='test')
        product = ProductMaster.objects.create(chain=chain, name='Tomato', stock_unit='piece')
        lot = StoreLot.objects.create(
            branch=branch, product=product, lot_code='LOT-1', quantity=1,
            regular_price=Decimal('200'), sale_price=Decimal('150'),
            expiry_date=timezone.localdate() + timedelta(days=1),
            date_kind=StoreLot.DateKind.USE_BY,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductMaster.objects.filter(pk=product.pk).update(net_weight_grams=Decimal('-1'))
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreLot.objects.filter(pk=lot.pk).update(quantity=-1)
