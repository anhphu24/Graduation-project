"""PostgreSQL-only row-lock regression test; skipped by in-memory schema checks."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TransactionTestCase
from django.utils import timezone

from stores.models import Branch, Chain, Membership

from .models import AuditLog, CouponRedemption, CouponTemplate
from .services import issue_coupon, redeem_coupon


@skipUnless(connection.vendor == 'postgresql', 'Requires PostgreSQL row-level locks')
class ConcurrentRedemptionTests(TransactionTestCase):
    def setUp(self):
        users = get_user_model()
        customer = users.objects.create_user(username='concurrent_customer')
        self.staff = users.objects.create_user(username='concurrent_staff')
        chain = Chain.objects.create(name='Concurrent Chain')
        self.branch = Branch.objects.create(chain=chain, name='Concurrent Branch', address='Test', store_code='TEST-CONCURRENT', partner_type='test')
        Membership.objects.create(user=self.staff, chain=chain, branch=self.branch, permission_role='test')
        template = CouponTemplate.objects.create(
            branch=self.branch, code='TEST-OFFER', title='Test offer', terms='At register', discount_kind='yen',
            discount_value=Decimal('50'), valid_from=timezone.now() - timedelta(minutes=1),
            valid_until=timezone.now() + timedelta(days=1))
        self.token = issue_coupon(customer=customer, template_id=template.pk).token

    def _attempt(self, barrier, request_key):
        try:
            barrier.wait(timeout=10)
            return redeem_coupon(staff=self.staff, token=self.token, branch_id=self.branch.pk,
                                 request_key=request_key).pk
        finally:
            connections.close_all()

    def test_simultaneous_retry_creates_one_redemption(self):
        request_key = uuid.uuid4()
        barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self._attempt, barrier, request_key)
            second = executor.submit(self._attempt, barrier, request_key)
            self.assertEqual(first.result(timeout=20), second.result(timeout=20))
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.REDEEM).count(), 1)

    def test_simultaneous_distinct_keys_only_one_succeeds(self):
        barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            attempts = [executor.submit(self._attempt, barrier, uuid.uuid4()) for _ in range(2)]
            outcomes = []
            for future in attempts:
                try:
                    outcomes.append(('redeemed', future.result(timeout=20)))
                except ValidationError:
                    outcomes.append(('already_redeemed', None))
        self.assertCountEqual([kind for kind, _ in outcomes], ['redeemed', 'already_redeemed'])
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.REDEEM).count(), 1)
