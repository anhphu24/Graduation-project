"""Phase 3.4B pricing and stock integrity on isolated PostgreSQL test data."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.errors import Conflict
from api.test_coupons import CouponFixture
from catalog.models import StockMovement, StoreLot
from catalog.api_services import adjust_store_lot
from catalog.pricing import effective_lot_price
from coupons.api_services import redeem_verified_coupon
from coupons.models import CouponRedemption, RedemptionItem, CouponTemplate
from stores.models import Membership, TimeSaleWindow


TOKYO = ZoneInfo('Asia/Tokyo')


class PricingAndInventoryTests(CouponFixture, TestCase):
    def setUp(self):
        self.make_fixture()
        self.manager = get_user_model().objects.create_user(username=f'manager-{uuid.uuid4().hex[:8]}')
        Membership.objects.create(user=self.manager, chain=self.chain, branch=self.branch, permission_role='manager')
        self.manager_client = APIClient()
        self.manager_client.force_authenticate(self.manager)

    def window(self, *, kind='percent', value='10.00', start=time(16), end=time(18), position=1):
        return TimeSaleWindow.objects.create(
            branch=self.branch, lot=self.lot, label='夕方の割引',
            start_time=start, end_time=end, position=position, active=True,
            effective_from=timezone.localdate() - timedelta(days=1),
            effective_until=timezone.localdate() + timedelta(days=1),
            discount_kind=kind, discount_value=Decimal(value),
        )

    def test_tokyo_half_open_window_and_floor(self):
        self.window()
        day = timezone.localdate()
        def at(hour, minute):
            return datetime.combine(day, time(hour, minute), TOKYO)
        self.assertEqual(effective_lot_price(self.lot, at=at(15, 59)).unit_price, Decimal('151.00'))
        self.assertEqual(effective_lot_price(self.lot, at=at(16, 0)).unit_price, Decimal('136.00'))
        self.assertEqual(effective_lot_price(self.lot, at=at(17, 59)).time_sale_discount, Decimal('15'))
        self.assertEqual(effective_lot_price(self.lot, at=at(18, 0)).unit_price, Decimal('151.00'))

    def test_overlapping_window_rejected_adjacent_accepted(self):
        self.window()
        with self.assertRaises(Exception):
            self.window(start=time(17), end=time(19), position=2)
        self.window(start=time(18), end=time(20), position=2)
        with self.assertRaises(Exception):
            self.window(kind='fixed', value='152', position=3)

    def test_active_schedule_cannot_outlive_or_target_expired_lot(self):
        from django.core.exceptions import ValidationError as ModelValidationError
        window = self.window()
        window.effective_until = self.lot.expiry_date + timedelta(days=1)
        with self.assertRaises(ModelValidationError):
            window.save()
        self.lot.active = False
        self.lot.save(update_fields=['active'])
        window.effective_until = self.lot.expiry_date
        with self.assertRaises(ModelValidationError):
            window.save()

    def test_manager_schedule_api_and_staff_rejection(self):
        url = f'/api/v1/branches/{self.branch.pk}/time-sales'
        data = {'lot_id': self.lot.pk, 'label': '夕方', 'start_time': '16:00', 'end_time': '18:00',
                'effective_from': str(timezone.localdate()),
                'effective_until': str(timezone.localdate() + timedelta(days=1)),
                'discount_kind': 'fixed', 'discount_value': '20.00', 'position': 1, 'active': True}
        self.assertEqual(self.staff_client.post(url, data, format='json').status_code, 403)
        created = self.manager_client.post(url, data, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.manager_client.get(url).status_code, 200)
        self.assertEqual(self.manager_client.patch(f'{url}/{created.data["id"]}', {'label': '夜'}, format='json').status_code, 200)

    def test_redeem_deducts_once_retries_and_persists_snapshots(self):
        token = self.issue().data['token']
        payload = self.redemption_payload()
        first = self.staff_client.post(self.redeem_url(token), payload, format='json')
        self.assertEqual(first.status_code, 201)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 8)
        movement = StockMovement.objects.get(kind=StockMovement.Kind.REDEMPTION)
        self.assertEqual((movement.quantity_before, movement.quantity_after), (10, 8))
        self.assertEqual(RedemptionItem.objects.get().confirmed_lot_id, self.lot.pk)
        self.assertEqual(self.staff_client.post(self.redeem_url(token), payload, format='json').status_code, 200)
        self.assertEqual(StockMovement.objects.count(), 1)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 8)
        bad = dict(payload, items=[dict(payload['items'][0], recipe_set_item_id=999999)])
        self.assertEqual(self.staff_client.post(self.redeem_url(token), bad, format='json').status_code, 409)

    def test_same_product_replacement_and_server_price_validation(self):
        other = self.make_lot(self.product, 'replacement', Decimal('120.00'))
        token = self.issue().data['token']
        line = {'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                'confirmed_unit_price': '120.00', 'confirmed_lot_id': other.pk}
        result = self.staff_client.post(self.redeem_url(token), self.redemption_payload(items=[line]), format='json')
        self.assertEqual(result.status_code, 201)
        other.refresh_from_db()
        self.assertEqual(other.quantity, 8)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 10)
        self.assertEqual(RedemptionItem.objects.get().confirmed_lot_id, other.pk)

    def test_failed_redemption_rolls_back_stock_and_movement(self):
        token = self.issue().data['token']
        with patch('coupons.api_services.StockMovement.objects.create', side_effect=RuntimeError('failure')):
            self.assertEqual(self.staff_client.post(self.redeem_url(token), self.redemption_payload(), format='json').status_code, 500)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 10)
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(StockMovement.objects.exists())

    def test_adjustment_and_legacy_patch_are_audited(self):
        url = f'/api/v1/branches/{self.branch.pk}/inventory/lots/{self.lot.pk}/adjustments'
        data = {'request_key': str(uuid.uuid4()), 'quantity_delta': -2, 'reason': '店頭販売'}
        self.assertEqual(self.staff_client.post(url, data, format='json').status_code, 403)
        self.assertEqual(self.manager_client.post(url, data, format='json').status_code, 201)
        self.assertEqual(self.manager_client.post(url, data, format='json').status_code, 200)
        self.assertEqual(StockMovement.objects.count(), 1)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 8)
        detail = f'/api/v1/branches/{self.branch.pk}/inventory/lots/{self.lot.pk}'
        self.assertEqual(self.manager_client.patch(detail, {'quantity': 7}, format='json').status_code, 200)
        self.assertEqual(StockMovement.objects.filter(kind=StockMovement.Kind.LEGACY_PATCH).count(), 1)
        another = get_user_model().objects.create_user(username=f'manager-two-{uuid.uuid4().hex[:8]}')
        Membership.objects.create(user=another, chain=self.chain, branch=self.branch, permission_role='manager')
        another_client = APIClient()
        another_client.force_authenticate(another)
        self.assertEqual(another_client.post(url, data, format='json').status_code, 409)

    def test_price_change_after_issue_uses_checkout_price_and_issued_coupon_terms(self):
        token = self.issue().data['token']
        self.window(start=time(0), end=time(23, 59, 59, 999999))
        self.lot.sale_price = Decimal('153.00')
        self.lot.save(update_fields=['sale_price'])
        self.template.discount_value = Decimal('80.00')
        self.template.save(update_fields=['discount_value'])
        stale = self.staff_client.post(self.redeem_url(token), self.redemption_payload(), format='json')
        self.assertEqual(stale.status_code, 400)
        payload = self.redemption_payload(items=[{
            'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
            'confirmed_unit_price': '138.00',
        }])
        result = self.staff_client.post(self.redeem_url(token), payload, format='json')
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data['applied_discount_amount'], '50.00')
        item = RedemptionItem.objects.get()
        self.assertEqual(item.base_sale_price_snapshot, Decimal('153.00'))
        self.assertEqual(item.time_sale_discount_snapshot, Decimal('15.00'))

    def test_invalid_replacement_and_aggregate_lot_quantity(self):
        replacement = self.make_lot(self.product, 'replacement', Decimal('151.00'))
        replacement.quantity = 1
        replacement.save(update_fields=['quantity'])
        token = self.issue().data['token']
        line = {'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                'confirmed_unit_price': '151.00', 'confirmed_lot_id': replacement.pk}
        self.assertEqual(self.staff_client.post(self.redeem_url(token),
            self.redemption_payload(items=[line]), format='json').status_code, 409)
        wrong = dict(line, confirmed_lot_id=self.optional_lot.pk, confirmed_unit_price='50.00')
        self.assertEqual(self.staff_client.post(self.redeem_url(token),
            self.redemption_payload(items=[wrong]), format='json').status_code, 400)
        replacement.quantity = 10
        replacement.expiry_date = timezone.localdate() - timedelta(days=1)
        replacement.save(update_fields=['quantity', 'expiry_date'])
        self.assertEqual(self.staff_client.post(self.redeem_url(token),
            self.redemption_payload(items=[line]), format='json').status_code, 409)
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(StockMovement.objects.exists())

    def test_two_selected_lines_on_same_confirmed_lot_aggregate_stock(self):
        second_selected_lot = self.make_lot(self.product, 'second-selection', Decimal('151.00'))
        second_item = self.make_set_item(second_selected_lot, quantity=1)
        self.item.quantity = 1
        self.item.save(update_fields=['quantity'])
        replacement = self.make_lot(self.product, 'one-in-stock', Decimal('151.00'))
        replacement.quantity = 1
        replacement.save(update_fields=['quantity'])
        token = self.issue().data['token']
        lines = [
            {'recipe_set_item_id': item.pk, 'verified_quantity': 1,
             'confirmed_unit_price': '151.00', 'confirmed_lot_id': replacement.pk}
            for item in (self.item, second_item)
        ]
        result = self.staff_client.post(self.redeem_url(token),
            self.redemption_payload(items=lines), format='json')
        self.assertEqual(result.status_code, 409)
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(StockMovement.objects.exists())
        replacement.refresh_from_db()
        self.assertEqual(replacement.quantity, 1)

    def test_historical_redemption_exact_retry_keeps_null_lot_and_stock(self):
        token = self.issue().data['token']
        from coupons.models import CustomerCoupon
        coupon = CustomerCoupon.objects.get(token=token)
        key = uuid.uuid4()
        verified_at = timezone.now()
        old = CouponRedemption.objects.create(
            coupon=coupon, branch=self.branch, staff=self.staff, request_key=key,
            redeemed_at=verified_at, verified_at=verified_at,
            applied_discount_amount=Decimal('50.00'),
        )
        RedemptionItem.objects.create(
            redemption=old, recipe_set_item=self.item, verified_quantity=2,
            confirmed_unit_price=Decimal('151.00'), unit_weight_grams_snapshot=Decimal('200.00'),
            waste_reduction_eligible_snapshot=True,
        )
        result = self.staff_client.post(self.redeem_url(token), self.redemption_payload(
            key=key, verified_at=verified_at), format='json')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 10)

    def test_percentage_coupon_applies_after_time_sale_with_yen_floor(self):
        self.template.discount_kind = CouponTemplate.DiscountKind.PERCENT
        self.template.discount_value = Decimal('10.00')
        self.template.save(update_fields=['discount_kind', 'discount_value'])
        token = self.issue().data['token']
        self.window(start=time(0), end=time(23, 59, 59, 999999))
        self.assertEqual(self.staff_client.post(self.redeem_url(token), self.redemption_payload(
            discount='27.00', items=[{'recipe_set_item_id': self.item.pk,
                                     'verified_quantity': 2, 'confirmed_unit_price': '136.00'}]
        ), format='json').status_code, 201)
        self.assertEqual(CouponRedemption.objects.get().applied_discount_amount, Decimal('27.00'))


class ConcurrentStockTests(CouponFixture, TransactionTestCase):
    def setUp(self):
        self.make_fixture()

    def test_final_units_only_redeemed_once_across_two_coupons(self):
        self.lot.quantity = 2
        self.lot.save(update_fields=['quantity'])
        first_token = self.issue().data['token']
        other = CouponTemplate.objects.create(
            branch=self.branch, code='SECOND', title='Second', terms='At checkout',
            discount_kind='yen', discount_value=Decimal('50.00'),
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1), recipe=self.recipe,
        )
        from coupons.models import CouponTargetProduct
        CouponTargetProduct.objects.create(template=other, product=self.product,
                                           required_quantity=2, required=True, position=1)
        second_token = self.customer_client.post('/api/v1/me/coupons', {
            'template_id': other.pk, 'recipe_set_id': self.recipe_set.pk,
        }, format='json').data['token']
        barrier = threading.Barrier(2)
        def run(token):
            close_old_connections()
            try:
                staff = get_user_model().objects.get(pk=self.staff.pk)
                payload = {'request_key': uuid.uuid4(), 'applied_discount_amount': Decimal('50.00'),
                           'verified_at': timezone.now(), 'items': [{
                               'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                               'confirmed_unit_price': Decimal('151.00'),
                           }]}
                barrier.wait(timeout=10)
                try:
                    redeem_verified_coupon(staff=staff, token=token, branch_id=self.branch.pk, payload=payload)
                    return 'created'
                except Conflict:
                    return 'conflict'
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, [first_token, second_token]))
        self.assertCountEqual(results, ['created', 'conflict'])
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 0)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_manual_adjustment_and_redemption_serialize_final_units(self):
        self.lot.quantity = 2
        self.lot.save(update_fields=['quantity'])
        token = self.issue().data['token']
        manager = get_user_model().objects.create_user(username=f'manager-{uuid.uuid4().hex[:8]}')
        Membership.objects.create(user=manager, chain=self.chain, branch=self.branch, permission_role='manager')
        barrier = threading.Barrier(2)
        def redeem():
            close_old_connections()
            try:
                staff = get_user_model().objects.get(pk=self.staff.pk)
                payload = {'request_key': uuid.uuid4(), 'applied_discount_amount': Decimal('50.00'),
                           'verified_at': timezone.now(), 'items': [{
                               'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                               'confirmed_unit_price': Decimal('151.00'),
                           }]}
                barrier.wait(timeout=10)
                try:
                    redeem_verified_coupon(staff=staff, token=token, branch_id=self.branch.pk, payload=payload)
                    return 'created'
                except Conflict:
                    return 'conflict'
            finally:
                close_old_connections()
        def adjust():
            close_old_connections()
            try:
                actor = get_user_model().objects.get(pk=manager.pk)
                barrier.wait(timeout=10)
                try:
                    adjust_store_lot(staff=actor, branch_id=self.branch.pk, lot_id=self.lot.pk,
                                     request_key=uuid.uuid4(), quantity_delta=-1, reason='店頭販売')
                    return 'created'
                except Conflict:
                    return 'conflict'
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(redeem), pool.submit(adjust)]
            values = [future.result() for future in results]
        self.assertCountEqual(values, ['created', 'conflict'])
        self.assertEqual(StockMovement.objects.count(), 1)
        self.lot.refresh_from_db()
        self.assertIn(self.lot.quantity, (0, 1))
