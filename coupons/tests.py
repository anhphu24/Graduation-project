"""Integrity checks for manual cashier verification records."""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from catalog.models import ProductMaster, StoreLot
from recipes.models import Recipe, RecipeSet, RecipeSetItem
from stores.models import Branch, Chain, Membership

from .models import CouponRedemption, CouponTargetProduct, CouponTemplate, CustomerCoupon, RedemptionItem
from .services import redeem_coupon


class CashierRecordSchemaTests(TestCase):
    def test_new_template_requires_code(self):
        chain = Chain.objects.create(name='Code test chain')
        branch = Branch.objects.create(
            chain=chain, name='Code test branch', address='Address',
            store_code='TEST-CODE', partner_type='test',
        )
        now = timezone.now()
        with self.assertRaises(ValidationError):
            CouponTemplate.objects.create(
                branch=branch, title='Offer', terms='At register', discount_kind='yen',
                discount_value=Decimal('20'), valid_from=now - timedelta(minutes=1),
                valid_until=now + timedelta(days=1),
            )

    def setUp(self):
        users = get_user_model()
        self.customer = users.objects.create_user(username='cashier-customer')
        self.staff = users.objects.create_user(username='cashier-staff')
        self.chain = Chain.objects.create(name='Chain')
        self.branch = Branch.objects.create(chain=self.chain, name='Branch', address='Address', store_code='TEST-BRANCH', partner_type='test')
        self.membership = Membership.objects.create(user=self.staff, chain=self.chain, branch=self.branch, permission_role='staff')
        self.product = ProductMaster.objects.create(chain=self.chain, name='Tomato', stock_unit='piece')
        lot = StoreLot.objects.create(
            branch=self.branch, product=self.product, lot_code='LOT-1', quantity=2,
            regular_price=Decimal('200'), sale_price=Decimal('150'),
            expiry_date=timezone.localdate() + timedelta(days=1), date_kind=StoreLot.DateKind.USE_BY,
        )
        recipe = Recipe.objects.create(title='Recipe', instructions='Cook', source=Recipe.Source.EDITORIAL)
        self.recipe_set = RecipeSet.objects.create(customer=self.customer, branch=self.branch, recipe=recipe)
        self.item = RecipeSetItem.objects.create(
            recipe_set=self.recipe_set, lot=lot, quantity=1, product_name_snapshot=self.product.name,
            regular_price_snapshot=lot.regular_price, sale_price_snapshot=lot.sale_price,
        )
        now = timezone.now()
        template = CouponTemplate.objects.create(
            branch=self.branch, code='TEST-OFFER', title='Offer', terms='At register', discount_kind='yen',
            discount_value=Decimal('20'), valid_from=now - timedelta(minutes=1),
            valid_until=now + timedelta(days=1),
        )
        self.coupon = CustomerCoupon.objects.create(
            template=template, customer=self.customer, branch=self.branch,
            chain_name=self.chain.name, branch_name=self.branch.name, title=template.title,
            terms=template.terms, discount_kind=template.discount_kind,
            discount_value=template.discount_value, issued_at=now,
            expires_at=template.valid_until, recipe_set=self.recipe_set,
            min_required_items_snapshot=1, eligibility_snapshot={'product_ids': [self.product.pk]},
        )

    def create_redemption(self):
        return CouponRedemption.objects.create(
            coupon=self.coupon, branch=self.branch, staff=self.staff,
            request_key=uuid.uuid4(), redeemed_at=timezone.now(),
            applied_discount_amount=Decimal('20'), verified_at=timezone.now(),
        )

    def test_inactive_membership_cannot_redeem(self):
        self.membership.active = False
        self.membership.save(update_fields=['active'])
        with self.assertRaises(PermissionDenied):
            redeem_coupon(
                staff=self.staff, token=self.coupon.token, branch_id=self.branch.pk,
                request_key=uuid.uuid4(),
            )
        self.assertFalse(CouponRedemption.objects.exists())

    def test_eligible_item_requires_weight_even_when_model_validation_is_bypassed(self):
        redemption = self.create_redemption()
        with self.assertRaises(ValidationError):
            RedemptionItem.objects.create(
                redemption=redemption, recipe_set_item=self.item, verified_quantity=1,
                confirmed_unit_price=Decimal('150'), unit_weight_grams_snapshot=None,
                waste_reduction_eligible_snapshot=True,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            RedemptionItem.objects.bulk_create([RedemptionItem(
                redemption=redemption, recipe_set_item=self.item, verified_quantity=1,
                confirmed_unit_price=Decimal('150'), unit_weight_grams_snapshot=None,
                waste_reduction_eligible_snapshot=True,
            )])

    def test_redemption_item_must_belong_to_issued_recipe_set(self):
        other_set = RecipeSet.objects.create(
            customer=self.customer, branch=self.branch, recipe=self.recipe_set.recipe,
        )
        other_item = RecipeSetItem.objects.create(
            recipe_set=other_set, lot=self.item.lot, quantity=1,
            product_name_snapshot=self.product.name,
            regular_price_snapshot=self.item.lot.regular_price,
            sale_price_snapshot=self.item.lot.sale_price,
        )
        with self.assertRaises(ValidationError):
            RedemptionItem.objects.create(
                redemption=self.create_redemption(), recipe_set_item=other_item,
                verified_quantity=1, confirmed_unit_price=Decimal('150'),
                unit_weight_grams_snapshot=Decimal('100'), waste_reduction_eligible_snapshot=True,
            )

    def test_coupon_target_product_cannot_cross_chain(self):
        other_chain = Chain.objects.create(name='Other chain')
        foreign_product = ProductMaster.objects.create(chain=other_chain, name='Foreign', stock_unit='piece')
        with self.assertRaises(ValidationError):
            CouponTargetProduct.objects.create(
                template=self.coupon.template, product=foreign_product,
                required_quantity=1, required=True, position=1,
            )
