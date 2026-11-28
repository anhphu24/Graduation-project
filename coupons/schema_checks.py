import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from catalog.models import ProductMaster, StoreLot
from stores.models import Branch, Chain, Membership

from .models import AuditLog, CouponRedemption, CouponTemplate, CustomerCoupon
from .services import issue_coupon, redeem_coupon


class CouponFlowTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.customer = users.objects.create_user(username='customer', password='test-only')
        self.staff = users.objects.create_user(username='staff', password='test-only')
        self.other_staff = users.objects.create_user(username='other_staff', password='test-only')
        self.chain = Chain.objects.create(name='Demo Chain')
        self.branch = Branch.objects.create(chain=self.chain, name='North', address='North Street', store_code='TEST-N', partner_type='test')
        self.other = Branch.objects.create(chain=self.chain, name='South', address='South Street', store_code='TEST-S', partner_type='test')
        Membership.objects.create(user=self.staff, chain=self.chain, branch=self.branch, permission_role='test')
        Membership.objects.create(user=self.other_staff, chain=self.chain, branch=self.other, permission_role='test')
        self.template = CouponTemplate.objects.create(
            branch=self.branch, code='TEST-50', title='50 yen', terms='At register only', discount_kind='yen',
            discount_value=Decimal('50'), valid_from=timezone.now() - timedelta(hours=1),
            valid_until=timezone.now() + timedelta(days=1))
        product = ProductMaster.objects.create(chain=self.chain, name='Tomato', stock_unit='piece')
        self.lot = StoreLot.objects.create(
            branch=self.branch, product=product, lot_code='T1', quantity=5,
            regular_price=Decimal('200'), sale_price=Decimal('150'),
            expiry_date=timezone.localdate() + timedelta(days=1), date_kind=StoreLot.DateKind.USE_BY)

    def test_issue_is_idempotent_snapshots_terms_and_does_not_touch_stock(self):
        coupon = issue_coupon(customer=self.customer, template_id=self.template.pk)
        self.assertEqual(issue_coupon(customer=self.customer, template_id=self.template.pk).pk, coupon.pk)
        self.template.title = 'Changed title'
        self.template.terms = 'Changed terms'
        self.template.save()
        coupon.refresh_from_db()
        self.assertEqual((coupon.title, coupon.terms), ('50 yen', 'At register only'))
        self.assertEqual((coupon.chain_name, coupon.branch_name), ('Demo Chain', 'North'))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 5)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.ISSUE).count(), 1)
        coupon.title = 'Tampered'
        with self.assertRaises(ValidationError):
            coupon.save()

    def test_redeem_is_idempotent_and_branch_scoped(self):
        coupon = issue_coupon(customer=self.customer, template_id=self.template.pk)
        key = uuid.uuid4()
        with self.assertRaises(PermissionDenied):
            redeem_coupon(staff=self.other_staff, token=coupon.token, branch_id=self.branch.pk, request_key=key)
        with self.assertRaises(PermissionDenied):
            redeem_coupon(staff=self.staff, token=coupon.token, branch_id=self.other.pk, request_key=key)
        redemption = redeem_coupon(staff=self.staff, token=coupon.token, branch_id=self.branch.pk, request_key=key)
        self.assertEqual(redeem_coupon(staff=self.staff, token=coupon.token, branch_id=self.branch.pk, request_key=key).pk, redemption.pk)
        with self.assertRaises(ValidationError):
            redeem_coupon(staff=self.staff, token=coupon.token, branch_id=self.branch.pk, request_key=uuid.uuid4())
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.REDEEM).count(), 1)
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity, 5)

    def test_direct_redemption_write_checks_staff_membership(self):
        coupon = issue_coupon(customer=self.customer, template_id=self.template.pk)
        with self.assertRaises(ValidationError):
            CouponRedemption.objects.create(
                coupon=coupon, branch=self.branch, staff=self.other_staff,
                request_key=uuid.uuid4(), redeemed_at=timezone.now())

    def test_expiration_prevents_issue_and_redemption(self):
        self.template.valid_until = timezone.now() - timedelta(minutes=1)
        self.template.save()
        with self.assertRaises(ValidationError):
            issue_coupon(customer=self.customer, template_id=self.template.pk)
        self.template.valid_until = timezone.now() + timedelta(days=1)
        self.template.save()
        coupon = issue_coupon(customer=self.customer, template_id=self.template.pk)
        CustomerCoupon.objects.filter(pk=coupon.pk).update(
            issued_at=timezone.now() - timedelta(days=2),
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        with self.assertRaises(ValidationError):
            redeem_coupon(staff=self.staff, token=coupon.token, branch_id=self.branch.pk, request_key=uuid.uuid4())
