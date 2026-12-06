"""Dashboard totals use only complete, branch-scoped cashier confirmations."""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from catalog.models import ProductMaster
from coupons.models import CouponRedemption, CouponTargetProduct, CouponTemplate, CustomerCoupon
from recipes.models import RecipeIngredient
from stores.models import Membership

from .test_coupons import CouponFixture


class DashboardApiTests(CouponFixture, TestCase):
    def setUp(self):
        self.make_fixture()

    def dashboard(self, branch=None):
        return self.staff_client.get(f'/api/v1/branches/{(branch or self.branch).pk}/dashboard')

    def test_eligible_confirmed_totals_and_duplicate_retry(self):
        token = self.issue().data['token']
        payload = self.redemption_payload()
        self.assertEqual(self.dashboard().data['coupon_redemption_count'], 0)
        self.assertEqual(self.staff_client.post(self.redeem_url(token), payload, format='json').status_code, 201)
        self.assertEqual(self.staff_client.post(self.redeem_url(token), payload, format='json').status_code, 200)
        result = self.dashboard()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data['food_waste_reduction_kg'], '0.40000')
        self.assertEqual(result.data['co2_reduction_kg'], '0.850000')
        self.assertTrue(result.data['co2_available'])
        self.assertEqual(result.data['related_sales_revenue_yen'], '252.00')
        self.assertEqual(result.data['coupon_redemption_count'], 1)
        Membership.objects.create(user=self.staff, chain=self.chain,
                                  branch=self.other_branch, permission_role='staff')
        self.assertEqual(self.dashboard(self.other_branch).data['coupon_redemption_count'], 0)

    def test_missing_factor_marks_co2_unavailable_without_losing_other_totals(self):
        self.chain.co2_factor_kg_per_kg = None
        self.chain.save()
        token = self.issue().data['token']
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), self.redemption_payload(), format='json',
        ).status_code, 201)
        result = self.dashboard().data
        self.assertFalse(result['co2_available'])
        self.assertIsNone(result['co2_reduction_kg'])
        self.assertEqual(result['food_waste_reduction_kg'], '0.40000')
        self.assertEqual(result['related_sales_revenue_yen'], '252.00')

    def test_co2_estimate_uses_factor_snapshot_from_cashier_confirmation(self):
        token = self.issue().data['token']
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), self.redemption_payload(), format='json',
        ).status_code, 201)
        redemption = CouponRedemption.objects.get(coupon__token=token)
        self.assertEqual(redemption.co2_factor_snapshot, Decimal('2.1250'))

        self.chain.co2_factor_kg_per_kg = Decimal('3.0000')
        self.chain.save(update_fields=['co2_factor_kg_per_kg'])
        result = self.dashboard().data
        self.assertEqual(result['food_waste_reduction_kg'], '0.40000')
        self.assertEqual(result['co2_reduction_kg'], '0.850000')
        self.assertTrue(result['co2_available'])

    def test_purchased_optional_target_contributes_to_co2_estimate(self):
        token = self.issue().data['token']
        payload = self.redemption_payload(items=[
            {'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
             'confirmed_unit_price': '151.00'},
            {'recipe_set_item_id': self.optional_item.pk, 'verified_quantity': 1,
             'confirmed_unit_price': '50.00'},
        ])
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), payload, format='json',
        ).status_code, 201)
        result = self.dashboard().data
        self.assertEqual(result['food_waste_reduction_kg'], '0.70000')
        self.assertEqual(result['co2_reduction_kg'], '1.487500')
        self.assertEqual(result['related_sales_revenue_yen'], '302.00')

    def test_reference_factor_and_non_target_product_are_accounted_separately(self):
        self.chain.co2_factor_kg_per_kg = Decimal('2.1200')
        self.chain.save(update_fields=['co2_factor_kg_per_kg'])
        other_product = ProductMaster.objects.create(
            chain=self.chain, name='Non-target', stock_unit='piece',
            net_weight_grams=Decimal('100.00'),
        )
        RecipeIngredient.objects.create(
            recipe=self.recipe, product=other_product,
            ingredient_role='optional', required=False,
        )
        other_item = self.make_set_item(
            self.make_lot(other_product, 'L3', Decimal('20.00')), quantity=1,
        )
        token = self.issue().data['token']
        payload = self.redemption_payload(items=[
            {'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
             'confirmed_unit_price': '151.00'},
            {'recipe_set_item_id': other_item.pk, 'verified_quantity': 1,
             'confirmed_unit_price': '20.00'},
        ])
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), payload, format='json',
        ).status_code, 201)
        result = self.dashboard().data
        self.assertEqual(result['food_waste_reduction_kg'], '0.40000')
        self.assertEqual(result['co2_reduction_kg'], '0.848000')
        self.assertEqual(result['related_sales_revenue_yen'], '252.00')

    def test_unknown_historical_factor_does_not_become_zero_after_new_purchase(self):
        self.chain.co2_factor_kg_per_kg = None
        self.chain.save(update_fields=['co2_factor_kg_per_kg'])
        first_token = self.issue().data['token']
        self.assertEqual(self.staff_client.post(
            self.redeem_url(first_token), self.redemption_payload(), format='json',
        ).status_code, 201)

        self.chain.co2_factor_kg_per_kg = Decimal('2.1200')
        self.chain.save(update_fields=['co2_factor_kg_per_kg'])
        second_template = CouponTemplate.objects.create(
            branch=self.branch, code='SECOND', title='Second offer', terms='At checkout',
            discount_kind=CouponTemplate.DiscountKind.YEN,
            discount_value=Decimal('50.00'), valid_from=self.template.valid_from,
            valid_until=self.template.valid_until, recipe=self.recipe,
        )
        CouponTargetProduct.objects.create(
            template=second_template, product=self.product,
            required_quantity=2, required=True, position=1,
        )
        self.template = second_template
        second_token = self.issue().data['token']
        self.assertEqual(self.staff_client.post(
            self.redeem_url(second_token), self.redemption_payload(), format='json',
        ).status_code, 201)

        self.assertIsNone(CouponRedemption.objects.get(coupon__token=first_token).co2_factor_snapshot)
        self.assertEqual(CouponRedemption.objects.get(coupon__token=second_token).co2_factor_snapshot,
                         Decimal('2.1200'))
        result = self.dashboard().data
        self.assertFalse(result['co2_available'])
        self.assertIsNone(result['co2_reduction_kg'])
        self.assertEqual(result['food_waste_reduction_kg'], '0.80000')
        self.assertEqual(result['related_sales_revenue_yen'], '504.00')
        self.assertEqual(result['coupon_redemption_count'], 2)

    def test_incomplete_legacy_redemption_and_issued_only_coupon_are_excluded(self):
        now = timezone.now()
        legacy = CustomerCoupon.objects.create(
            template=self.template, customer=self.other_customer, branch=self.branch,
            chain_name=self.chain.name, branch_name=self.branch.name, title='Historical', terms='Historical',
            discount_kind='yen', discount_value=Decimal('50.00'), issued_at=now,
            expires_at=now + timedelta(days=1),
        )
        CouponRedemption.objects.create(
            coupon=legacy, branch=self.branch, staff=self.staff, request_key=uuid.uuid4(),
            redeemed_at=now,
        )
        self.assertEqual(self.dashboard().data['coupon_redemption_count'], 0)
        self.issue()
        self.assertEqual(self.dashboard().data['coupon_redemption_count'], 0)

    def test_customer_and_other_branch_cannot_read_dashboard(self):
        url = f'/api/v1/branches/{self.branch.pk}/dashboard'
        self.assertEqual(APIClient().get(url).status_code, 401)
        self.assertEqual(self.customer_client.get(url).status_code, 403)
        self.assertEqual(self.outsider_client.get(url).status_code, 403)
        self.assertEqual(self.dashboard(self.other_branch).status_code, 403)

    def test_malformed_snapshot_is_excluded(self):
        token = self.issue().data['token']
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), self.redemption_payload(), format='json',
        ).status_code, 201)
        CustomerCoupon.objects.filter(token=token).update(eligibility_snapshot={'legacy': True})
        self.assertEqual(self.dashboard().data['coupon_redemption_count'], 0)
