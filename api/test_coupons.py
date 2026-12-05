"""Phase 3.0B HTTP and transaction checks on isolated PostgreSQL tests."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Profile
from catalog.models import ProductMaster, StoreLot
from coupons.api_services import redeem_verified_coupon
from coupons.models import (
    AuditLog, CouponRedemption, CouponTargetProduct, CouponTemplate,
    CustomerCoupon, RedemptionItem,
)
from recipes.models import Recipe, RecipeIngredient, RecipeSet, RecipeSetItem
from stores.models import Branch, Chain, Membership


class CouponFixture:
    def make_fixture(self):
        users = get_user_model()
        self.customer = users.objects.create_user(username=f'customer-{uuid.uuid4().hex[:8]}')
        self.other_customer = users.objects.create_user(username=f'other-{uuid.uuid4().hex[:8]}')
        self.staff = users.objects.create_user(username=f'staff-{uuid.uuid4().hex[:8]}')
        self.outsider = users.objects.create_user(username=f'outsider-{uuid.uuid4().hex[:8]}')
        for user in (self.customer, self.other_customer):
            Profile.objects.create(user=user, role='customer')
        Profile.objects.create(user=self.staff, role='shop')
        Profile.objects.create(user=self.outsider, role='shop')
        self.chain = Chain.objects.create(name=f'Chain-{uuid.uuid4().hex[:8]}', co2_factor_kg_per_kg=Decimal('2.1250'))
        self.branch = Branch.objects.create(
            chain=self.chain, name='Main', address='Tokyo', store_code=f'B-{uuid.uuid4().hex[:8]}',
            partner_type='test',
        )
        self.other_branch = Branch.objects.create(
            chain=self.chain, name='Other', address='Osaka', store_code=f'B-{uuid.uuid4().hex[:8]}',
            partner_type='test',
        )
        Membership.objects.create(user=self.staff, chain=self.chain, branch=self.branch, permission_role='staff')
        self.product = ProductMaster.objects.create(
            chain=self.chain, name='Tomato', stock_unit='piece', net_weight_grams=Decimal('200.00'),
        )
        self.optional_product = ProductMaster.objects.create(
            chain=self.chain, name='Tofu', stock_unit='piece', net_weight_grams=Decimal('300.00'),
        )
        self.lot = self.make_lot(self.product, 'L1', Decimal('151.00'))
        self.optional_lot = self.make_lot(self.optional_product, 'L2', Decimal('50.00'))
        self.recipe = Recipe.objects.create(title='Salad', instructions='Mix', source=Recipe.Source.EDITORIAL,
                                            is_customer_approved=True)
        RecipeIngredient.objects.create(recipe=self.recipe, product=self.product, ingredient_role='main')
        RecipeIngredient.objects.create(recipe=self.recipe, product=self.optional_product, ingredient_role='optional')
        self.recipe_set = RecipeSet.objects.create(customer=self.customer, branch=self.branch, recipe=self.recipe)
        self.item = self.make_set_item(self.lot, quantity=2)
        self.optional_item = self.make_set_item(self.optional_lot, quantity=1)
        now = timezone.now()
        self.template = CouponTemplate.objects.create(
            branch=self.branch, code='OFFER', title='Recipe offer', terms='At checkout',
            discount_kind=CouponTemplate.DiscountKind.YEN, discount_value=Decimal('50.00'),
            valid_from=now - timedelta(days=1), valid_until=now + timedelta(days=1), recipe=self.recipe,
        )
        CouponTargetProduct.objects.create(
            template=self.template, product=self.product, required_quantity=2,
            required=True, position=1,
        )
        CouponTargetProduct.objects.create(
            template=self.template, product=self.optional_product, required_quantity=1,
            required=False, position=2,
        )
        self.customer_client = APIClient()
        self.customer_client.force_authenticate(self.customer)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(self.staff)
        self.other_client = APIClient()
        self.other_client.force_authenticate(self.other_customer)
        self.outsider_client = APIClient()
        self.outsider_client.force_authenticate(self.outsider)

    def make_lot(self, product, code, sale_price):
        return StoreLot.objects.create(
            branch=self.branch, product=product, lot_code=code, quantity=10,
            regular_price=Decimal('200.00'), sale_price=sale_price,
            expiry_date=timezone.localdate() + timedelta(days=1),
            date_kind=StoreLot.DateKind.BEST_BEFORE, waste_reduction_eligible=True,
        )

    def make_set_item(self, lot, quantity):
        return RecipeSetItem.objects.create(
            recipe_set=self.recipe_set, lot=lot, quantity=quantity,
            product_name_snapshot=lot.product.name, regular_price_snapshot=lot.regular_price,
            sale_price_snapshot=lot.sale_price,
        )

    def issue(self):
        return self.customer_client.post('/api/v1/me/coupons', {
            'template_id': self.template.pk, 'recipe_set_id': self.recipe_set.pk,
        }, format='json')

    def redemption_payload(self, *, discount='50.00', key=None, verified_at=None, items=None):
        return {
            'request_key': str(key or uuid.uuid4()),
            'applied_discount_amount': discount,
            'verified_at': (verified_at or timezone.now()).isoformat(),
            'items': items if items is not None else [
                {'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                 'confirmed_unit_price': '151.00'},
            ],
        }

    def redeem_url(self, token):
        return f'/api/v1/branches/{self.branch.pk}/coupons/{token}/redemptions'


class CouponApiTests(CouponFixture, TestCase):
    def setUp(self):
        self.make_fixture()

    def test_new_issue_rejects_recipe_after_approval_revoked_but_retry_is_stable(self):
        self.recipe.is_customer_approved = False
        self.recipe.save(update_fields=['is_customer_approved'])
        self.assertEqual(self.issue().status_code, 409)
        self.assertFalse(CustomerCoupon.objects.exists())
        self.recipe.is_customer_approved = True
        self.recipe.save(update_fields=['is_customer_approved'])
        token = self.issue().data['token']
        self.recipe.is_customer_approved = False
        self.recipe.save(update_fields=['is_customer_approved'])
        self.assertEqual(self.issue().data['token'], token)

    def test_redemption_confirmation_cannot_precede_issuance(self):
        token = self.issue().data['token']
        coupon = CustomerCoupon.objects.get(token=token)
        earlier = coupon.issued_at - timedelta(seconds=1)
        response = self.staff_client.post(self.redeem_url(token), self.redemption_payload(verified_at=earlier),
                                          format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CouponRedemption.objects.exists())

    def test_public_templates_are_active_and_effective_only(self):
        response = APIClient().get(f'/api/v1/branches/{self.branch.pk}/coupon-templates')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.data['results']], [self.template.pk])
        self.template.active = False
        self.template.save()
        self.assertEqual(APIClient().get(
            f'/api/v1/branches/{self.branch.pk}/coupon-templates?active=true'
        ).data['results'], [])

    def test_issue_checks_owner_branch_required_products_and_does_not_hold_stock(self):
        self.assertEqual(self.other_client.post('/api/v1/me/coupons', {
            'template_id': self.template.pk, 'recipe_set_id': self.recipe_set.pk,
        }, format='json').status_code, 404)
        self.assertEqual(self.outsider_client.post('/api/v1/me/coupons', {
            'template_id': self.template.pk, 'recipe_set_id': self.recipe_set.pk,
        }, format='json').status_code, 403)
        self.item.quantity = 1
        self.item.save()
        self.assertEqual(self.issue().status_code, 400)
        self.item.quantity = 2
        self.item.save()
        result = self.issue()
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data['recipe_set_id'], self.recipe_set.pk)
        self.assertEqual(self.issue().status_code, 200)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 10)
        self.assertEqual(CustomerCoupon.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.ISSUE).count(), 1)

    def test_issue_rejects_wrong_branch_expired_offer_and_unconfigured_offer(self):
        self.template.branch = self.other_branch
        self.template.save()
        self.assertEqual(self.issue().status_code, 409)
        self.template.branch = self.branch
        self.template.save()
        CouponTemplate.objects.filter(pk=self.template.pk).update(valid_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.issue().status_code, 409)
        CouponTemplate.objects.filter(pk=self.template.pk).update(valid_until=timezone.now() + timedelta(days=1))
        CouponTargetProduct.objects.filter(template=self.template).delete()
        self.assertEqual(self.issue().status_code, 409)

    def test_exact_issue_retry_remains_idempotent_after_template_deactivation(self):
        token = self.issue().data['token']
        self.template.active = False
        self.template.save()
        response = self.issue()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['token'], token)
        self.assertEqual(CustomerCoupon.objects.count(), 1)

    def test_new_coupon_post_requires_session_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.customer)
        url = '/api/v1/me/coupons'
        body = {'template_id': self.template.pk, 'recipe_set_id': self.recipe_set.pk}
        self.assertEqual(client.post(url, body, content_type='application/json').status_code, 403)
        client.get('/api/v1/auth/csrf')
        token = client.cookies['csrftoken'].value
        self.assertEqual(client.post(
            url, body, content_type='application/json', HTTP_X_CSRFTOKEN=token,
        ).status_code, 201)

    def test_coupon_reads_are_owner_scoped_and_status_is_derived(self):
        token = self.issue().data['token']
        self.assertEqual(self.other_client.get(f'/api/v1/me/coupons/{token}').status_code, 404)
        self.assertEqual(self.customer_client.get(f'/api/v1/me/coupons/{token}').data['status'], 'ACQUIRED')
        self.assertEqual(self.customer_client.get('/api/v1/me/coupons?status=ACQUIRED').data['count'], 1)
        self.assertEqual(self.customer_client.get('/api/v1/me/coupons?status=bogus').status_code, 400)
        self.assertEqual(APIClient().get('/api/v1/me/coupons').status_code, 401)
        CustomerCoupon.objects.filter(token=token).update(
            issued_at=timezone.now() - timedelta(days=2),
            expires_at=timezone.now() - timedelta(days=1),
        )
        self.assertEqual(self.customer_client.get(f'/api/v1/me/coupons/{token}').data['status'], 'EXPIRED')

    def test_cashier_verify_is_read_only_and_branch_restricted(self):
        token = self.issue().data['token']
        url = f'/api/v1/branches/{self.branch.pk}/coupons/verify'
        self.assertEqual(self.outsider_client.post(url, {'token': token}, format='json').status_code, 403)
        self.assertEqual(self.customer_client.post(url, {'token': token}, format='json').status_code, 403)
        self.assertEqual(self.staff_client.post(
            f'/api/v1/branches/{self.other_branch.pk}/coupons/verify', {'token': token}, format='json'
        ).status_code, 403)
        result = self.staff_client.post(url, {'token': token}, format='json')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data['verification_status'], 'VALID')
        self.assertFalse(CouponRedemption.objects.exists())

    def test_cashier_rejects_legacy_membership_without_explicit_role(self):
        token = self.issue().data['token']
        membership = Membership.objects.get(user=self.staff, branch=self.branch)
        for role in (None, 'cashier'):
            Membership.objects.filter(pk=membership.pk).update(permission_role=role)
            self.assertEqual(self.staff_client.post(
                f'/api/v1/branches/{self.branch.pk}/coupons/verify',
                {'token': token}, format='json',
            ).status_code, 403)
            self.assertEqual(self.staff_client.post(
                self.redeem_url(token), self.redemption_payload(), format='json',
            ).status_code, 403)
        self.assertFalse(CouponRedemption.objects.exists())

    def test_verify_marks_only_campaign_targets_as_discount_eligible(self):
        CouponTargetProduct.objects.filter(template=self.template, product=self.optional_product).delete()
        token = self.issue().data['token']
        result = self.staff_client.post(
            f'/api/v1/branches/{self.branch.pk}/coupons/verify',
            {'token': token}, format='json',
        )
        self.assertEqual(result.status_code, 200)
        by_product = {item['product_id']: item for item in result.data['expected_items']}
        self.assertTrue(by_product[self.product.pk]['eligible'])
        self.assertFalse(by_product[self.optional_product.pk]['eligible'])
        self.assertEqual(self.staff_client.post(self.redeem_url(token),
            self.redemption_payload(items=[
                {'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                 'confirmed_unit_price': '151.00'},
                {'recipe_set_item_id': self.optional_item.pk, 'verified_quantity': 1,
                 'confirmed_unit_price': '50.00'},
            ]), format='json').status_code, 201)

    def test_fixed_discount_purchase_evidence_and_idempotent_retry(self):
        token = self.issue().data['token']
        url = self.redeem_url(token)
        data = self.redemption_payload()
        self.assertEqual(self.staff_client.post(url, {}, format='json').status_code, 400)
        self.assertEqual(self.staff_client.post(url, {
            **data, 'items': [{**data['items'][0], 'verified_quantity': 1}],
        }, format='json').status_code, 400)
        self.assertEqual(self.staff_client.post(url, {
            **data, 'applied_discount_amount': '40.00',
        }, format='json').status_code, 400)
        self.assertEqual(self.staff_client.post(url, {
            **data, 'items': [{**data['items'][0], 'unit_weight_grams_snapshot': '0.01'}],
        }, format='json').status_code, 400)
        self.assertFalse(CouponRedemption.objects.exists())
        result = self.staff_client.post(url, data, format='json')
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data['applied_discount_amount'], '50.00')
        self.assertEqual(result.data['co2_factor_snapshot'], '2.1250')
        line = RedemptionItem.objects.get()
        self.assertEqual(line.unit_weight_grams_snapshot, self.product.net_weight_grams)
        self.assertTrue(line.waste_reduction_eligible_snapshot)
        self.assertEqual(self.staff_client.post(url, data, format='json').status_code, 200)
        self.assertEqual(self.staff_client.post(url, {
            **data, 'applied_discount_amount': '49.00',
        }, format='json').status_code, 409)
        self.assertEqual(self.staff_client.post(url, {
            **data, 'request_key': str(uuid.uuid4()),
        }, format='json').status_code, 409)
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.REDEEM).count(), 1)
        self.assertEqual(self.staff_client.post(
            f'/api/v1/branches/{self.branch.pk}/coupons/verify', {'token': token}, format='json'
        ).status_code, 409)
        self.assertEqual(self.customer_client.get(f'/api/v1/me/coupons/{token}').data['status'], 'USED')

    def test_percentage_rounds_down_and_caps_at_eligible_subtotal(self):
        self.template.discount_kind = CouponTemplate.DiscountKind.PERCENT
        self.template.discount_value = Decimal('12.50')
        self.template.save()
        token = self.issue().data['token']
        self.template.discount_value = Decimal('90.00')
        self.template.save()
        payload = self.redemption_payload(discount='37.00')  # floor(2 * 151 * .125)
        self.assertEqual(self.staff_client.post(self.redeem_url(token), payload, format='json').status_code, 201)

    def test_fixed_discount_is_capped_at_eligible_purchase_amount(self):
        self.template.discount_value = Decimal('500.00')
        self.template.save()
        token = self.issue().data['token']
        payload = self.redemption_payload(discount='302.00')
        self.assertEqual(self.staff_client.post(self.redeem_url(token), payload, format='json').status_code, 201)

    def test_malformed_legacy_eligibility_snapshot_fails_closed(self):
        token = self.issue().data['token']
        CustomerCoupon.objects.filter(token=token).update(eligibility_snapshot={
            'version': 1, 'targets': [{}], 'selected_items': [{'recipe_set_item_id': self.item.pk}],
        })
        response = self.staff_client.post(f'/api/v1/branches/{self.branch.pk}/coupons/verify', {
            'token': token,
        }, format='json')
        self.assertEqual(response.status_code, 409)

    def test_malformed_selected_item_snapshot_fails_closed(self):
        token = self.issue().data['token']
        coupon = CustomerCoupon.objects.get(token=token)
        snapshot = coupon.eligibility_snapshot
        snapshot['selected_items'] = [{'recipe_set_item_id': {'bad': 'value'}, 'lot_id': self.lot.pk,
                                       'product_id': self.product.pk, 'quantity': '2'}]
        CustomerCoupon.objects.filter(pk=coupon.pk).update(eligibility_snapshot=snapshot)
        verify = self.staff_client.post(f'/api/v1/branches/{self.branch.pk}/coupons/verify', {
            'token': token,
        }, format='json')
        self.assertEqual(verify.status_code, 409)
        redeem = self.staff_client.post(self.redeem_url(token), self.redemption_payload(), format='json')
        self.assertEqual(redeem.status_code, 409)

    def test_expired_issued_coupon_cannot_be_verified_or_redeemed(self):
        token = self.issue().data['token']
        CustomerCoupon.objects.filter(token=token).update(
            issued_at=timezone.now() - timedelta(days=2),
            expires_at=timezone.now() - timedelta(days=1),
        )
        self.assertEqual(self.staff_client.post(
            f'/api/v1/branches/{self.branch.pk}/coupons/verify', {'token': token}, format='json',
        ).status_code, 409)
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), self.redemption_payload(), format='json',
        ).status_code, 409)
        self.assertFalse(CouponRedemption.objects.exists())

    def test_legacy_coupon_remains_readable_but_cannot_use_incomplete_cashier_flow(self):
        now = timezone.now()
        legacy = CustomerCoupon.objects.create(
            template=self.template, customer=self.customer, branch=self.branch,
            chain_name=self.chain.name, branch_name=self.branch.name, title='Legacy', terms='Legacy',
            discount_kind='yen', discount_value=Decimal('50.00'), issued_at=now,
            expires_at=now + timedelta(days=1),
        )
        self.assertEqual(self.customer_client.get(f'/api/v1/me/coupons/{legacy.token}').status_code, 200)
        verify = self.staff_client.post(f'/api/v1/branches/{self.branch.pk}/coupons/verify', {
            'token': str(legacy.token),
        }, format='json')
        self.assertEqual(verify.status_code, 409)
        self.assertEqual(CouponRedemption.objects.count(), 0)

    def test_rollback_on_missing_weight_does_not_write_redemption(self):
        token = self.issue().data['token']
        self.product.net_weight_grams = None
        self.product.save()
        self.assertEqual(self.staff_client.post(
            self.redeem_url(token), self.redemption_payload(), format='json'
        ).status_code, 409)
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(RedemptionItem.objects.exists())

    def test_item_write_failure_rolls_back_redemption_and_audit(self):
        token = self.issue().data['token']
        with patch('coupons.api_services.RedemptionItem.objects.create', side_effect=RuntimeError('test failure')):
            self.assertEqual(self.staff_client.post(
                self.redeem_url(token), self.redemption_payload(), format='json',
            ).status_code, 500)
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(RedemptionItem.objects.exists())
        self.assertFalse(AuditLog.objects.filter(action=AuditLog.Action.REDEEM).exists())


class ConcurrentRedemptionTests(CouponFixture, TransactionTestCase):
    def setUp(self):
        self.make_fixture()

    def test_two_cashiers_cannot_redeem_same_coupon_twice(self):
        token = self.issue().data['token']
        barrier = threading.Barrier(2)
        def run(key):
            close_old_connections()
            try:
                staff = get_user_model().objects.get(pk=self.staff.pk)
                payload = {
                    'request_key': key, 'applied_discount_amount': Decimal('50.00'),
                    'verified_at': timezone.now(),
                    'items': [{'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                               'confirmed_unit_price': Decimal('151.00')}],
                }
                barrier.wait(timeout=10)
                try:
                    redemption, created = redeem_verified_coupon(
                        staff=staff, token=token, branch_id=self.branch.pk, payload=payload,
                    )
                    return 'created' if created else 'retry'
                except Exception as exc:
                    return type(exc).__name__
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, [uuid.uuid4(), uuid.uuid4()]))
        self.assertCountEqual(results, ['created', 'Conflict'])
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(RedemptionItem.objects.count(), 1)

    def test_one_request_key_cannot_redeem_two_coupons_concurrently(self):
        first_token = self.issue().data['token']
        now = timezone.now()
        other_template = CouponTemplate.objects.create(
            branch=self.branch, code='OTHER-OFFER', title='Other offer', terms='At checkout',
            discount_kind='yen', discount_value=Decimal('50.00'),
            valid_from=now - timedelta(days=1), valid_until=now + timedelta(days=1),
            recipe=self.recipe,
        )
        CouponTargetProduct.objects.create(
            template=other_template, product=self.product,
            required_quantity=2, required=True, position=1,
        )
        second_token = self.customer_client.post('/api/v1/me/coupons', {
            'template_id': other_template.pk, 'recipe_set_id': self.recipe_set.pk,
        }, format='json').data['token']
        key = uuid.uuid4()
        barrier = threading.Barrier(2)

        def run(token):
            close_old_connections()
            try:
                staff = get_user_model().objects.get(pk=self.staff.pk)
                payload = {
                    'request_key': key, 'applied_discount_amount': Decimal('50.00'),
                    'verified_at': timezone.now(),
                    'items': [{'recipe_set_item_id': self.item.pk, 'verified_quantity': 2,
                               'confirmed_unit_price': Decimal('151.00')}],
                }
                barrier.wait(timeout=10)
                try:
                    _, created = redeem_verified_coupon(
                        staff=staff, token=token, branch_id=self.branch.pk, payload=payload,
                    )
                    return 'created' if created else 'retry'
                except Exception as exc:
                    return type(exc).__name__
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, [first_token, second_token]))
        self.assertCountEqual(results, ['created', 'Conflict'])
        self.assertEqual(CouponRedemption.objects.count(), 1)
