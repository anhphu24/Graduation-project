"""Atomic coupon acquisition tests on the isolated PostgreSQL test database."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.errors import Conflict
from coupons.api_services import acquire_recipe_set_coupon
from coupons.models import AuditLog, CustomerCoupon
from recipes.models import RecipeSet

from .test_coupons import CouponFixture


URL = '/api/v1/me/coupon-acquisitions'


class CouponAcquisitionTests(CouponFixture, TestCase):
    def setUp(self):
        self.make_fixture()

    def payload(self, *, items=None):
        return {
            'template_id': self.template.pk, 'branch_id': self.branch.pk,
            'recipe_id': self.recipe.pk,
            'items': items if items is not None else [
                {'lot_id': self.lot.pk, 'quantity': 2},
                {'lot_id': self.optional_lot.pk, 'quantity': 1},
            ],
        }

    def test_creates_set_and_coupon_once_without_reserving_inventory(self):
        before = RecipeSet.objects.count()
        result = self.customer_client.post(URL, self.payload(), format='json')
        self.assertEqual(result.status_code, 201)
        self.assertEqual(RecipeSet.objects.count(), before + 1)
        self.assertEqual(CustomerCoupon.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.ISSUE).count(), 1)
        self.assertEqual(result.data['coupon']['recipe_set_id'], result.data['recipe_set']['id'])
        self.assertEqual(len(result.data['recipe_set']['items']), 2)
        self.lot.refresh_from_db()
        self.optional_lot.refresh_from_db()
        self.assertEqual((self.lot.quantity, self.optional_lot.quantity), (10, 10))

    def test_exact_retry_after_response_loss_uses_original_set_and_coupon(self):
        original = self.customer_client.post(URL, self.payload(), format='json')
        self.template.active = False
        self.template.save(update_fields=['active'])
        self.lot.expiry_date = timezone.localdate() - timedelta(days=1)
        self.lot.save(update_fields=['expiry_date'])
        count = RecipeSet.objects.count()
        response = self.customer_client.post(URL, self.payload(items=list(reversed(self.payload()['items']))), format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, original.data)
        self.assertEqual(RecipeSet.objects.count(), count)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.ISSUE).count(), 1)

    def test_different_retry_conflicts_without_new_recipe_set(self):
        self.assertEqual(self.customer_client.post(URL, self.payload(), format='json').status_code, 201)
        count = RecipeSet.objects.count()
        changed = self.payload(items=[{'lot_id': self.lot.pk, 'quantity': 2}])
        self.assertEqual(self.customer_client.post(URL, changed, format='json').status_code, 409)
        self.assertEqual(RecipeSet.objects.count(), count)
        self.assertEqual(CustomerCoupon.objects.count(), 1)

    def test_coupon_rejection_rolls_back_new_set_and_audit(self):
        count = RecipeSet.objects.count()
        with patch('coupons.api_services.issue_recipe_set_coupon', side_effect=Conflict('Rejected for test.')):
            self.assertEqual(self.customer_client.post(URL, self.payload(), format='json').status_code, 409)
        self.assertEqual(RecipeSet.objects.count(), count)
        self.assertFalse(CustomerCoupon.objects.exists())
        self.assertFalse(AuditLog.objects.filter(action=AuditLog.Action.ISSUE).exists())

    def test_validates_offer_branch_recipe_items_and_permissions(self):
        count = RecipeSet.objects.count()
        self.assertEqual(APIClient().post(URL, self.payload(), format='json').status_code, 401)
        self.assertEqual(self.outsider_client.post(URL, self.payload(), format='json').status_code, 403)
        self.assertEqual(self.customer_client.post(URL, self.payload(items=[
            {'lot_id': self.lot.pk, 'quantity': 1},
        ]), format='json').status_code, 400)
        self.assertEqual(self.customer_client.post(URL, {
            **self.payload(), 'branch_id': self.other_branch.pk,
        }, format='json').status_code, 400)
        self.assertEqual(self.customer_client.post(URL, {
            **self.payload(), 'template_id': 999999,
        }, format='json').status_code, 404)
        self.assertEqual(RecipeSet.objects.count(), count)
        self.assertFalse(CustomerCoupon.objects.exists())

    def test_session_post_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.customer)
        self.assertEqual(client.post(URL, self.payload(), content_type='application/json').status_code, 403)
        client.get('/api/v1/auth/csrf')
        token = client.cookies['csrftoken'].value
        self.assertEqual(client.post(
            URL, self.payload(), content_type='application/json', HTTP_X_CSRFTOKEN=token,
        ).status_code, 201)


class ConcurrentCouponAcquisitionTests(CouponFixture, TransactionTestCase):
    def setUp(self):
        self.make_fixture()

    def acquire(self, *, optional_quantity, barrier):
        close_old_connections()
        try:
            customer = get_user_model().objects.get(pk=self.customer.pk)
            items = [
                {'lot_id': self.lot.pk, 'quantity': 2},
                {'lot_id': self.optional_lot.pk, 'quantity': optional_quantity},
            ]
            barrier.wait(timeout=10)
            try:
                coupon, recipe_set, created = acquire_recipe_set_coupon(
                    customer=customer, template_id=self.template.pk, branch_id=self.branch.pk,
                    recipe_id=self.recipe.pk, items=items,
                )
                return ('created' if created else 'retry', coupon.pk, recipe_set.pk)
            except Conflict:
                return ('conflict', None, None)
        finally:
            close_old_connections()

    def test_same_payload_across_tabs_creates_one_coupon_and_one_set(self):
        before = RecipeSet.objects.count()
        barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.acquire(optional_quantity=1, barrier=barrier), range(2)))
        self.assertCountEqual([result[0] for result in results], ['created', 'retry'])
        self.assertEqual(results[0][1:], results[1][1:])
        self.assertEqual(RecipeSet.objects.count(), before + 1)
        self.assertEqual(CustomerCoupon.objects.count(), 1)

    def test_different_payload_across_tabs_conflicts_without_orphan(self):
        before = RecipeSet.objects.count()
        barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda quantity: self.acquire(optional_quantity=quantity, barrier=barrier),
                [1, 2],
            ))
        self.assertCountEqual([result[0] for result in results], ['created', 'conflict'])
        self.assertEqual(RecipeSet.objects.count(), before + 1)
        self.assertEqual(CustomerCoupon.objects.count(), 1)
