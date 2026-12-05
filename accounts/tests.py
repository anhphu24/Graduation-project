"""Greenfield account and store-access regression tests."""

from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from stores.models import Branch, Chain, Membership
from stores.permissions import branches_for_user, can_manage_branch, memberships_for_user

from .models import PasswordResetThrottle, Profile, SocialIdentity
from .services import (
    consume_login_attempt,
    consume_password_reset_attempt,
    create_customer_account,
    deactivate_customer_account,
    refund_login_attempt,
    trusted_client_ip,
    update_customer_profile,
)


class CustomerAccountServiceTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.customer = users.objects.create_user(
            username="customer@example.com", email="customer@example.com", password="test-only-password",
        )
        self.shop = users.objects.create_user(
            username="shop@example.com", email="shop@example.com", password="test-only-password",
        )
        Profile.objects.create(user=self.customer, role="customer")
        Profile.objects.create(user=self.shop, role="shop")

    def test_customer_profile_update_persists_user_and_profile_together(self):
        updated = update_customer_profile(
            user=self.customer, family="Tanaka", given="Hana",
            family_kana="タナカ", given_kana="ハナ", email="new@example.com",
        )
        self.customer.refresh_from_db()
        self.customer.profile.refresh_from_db()
        self.assertEqual(updated.pk, self.customer.pk)
        self.assertEqual(
            (self.customer.last_name, self.customer.first_name, self.customer.email, self.customer.username),
            ("Tanaka", "Hana", "new@example.com", "new@example.com"),
        )
        self.assertEqual(
            (self.customer.profile.family_kana, self.customer.profile.given_kana),
            ("タナカ", "ハナ"),
        )

    def test_shop_cannot_update_customer_profile(self):
        with self.assertRaises(PermissionDenied):
            update_customer_profile(
                user=self.shop, family="Changed", given="Name",
                family_kana="ショップ", given_kana="ユーザー", email="changed@example.com",
            )
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.email, "shop@example.com")

    def test_customer_deactivation_disables_authentication(self):
        deactivated = deactivate_customer_account(user=self.customer)
        self.customer.refresh_from_db()
        self.assertEqual(deactivated.pk, self.customer.pk)
        self.assertFalse(self.customer.is_active)
        self.assertFalse(
            self.client.login(username="customer@example.com", password="test-only-password")
        )
        self.assertTrue(Profile.objects.filter(user=self.customer).exists())

    def test_shop_cannot_use_customer_deactivation(self):
        with self.assertRaises(PermissionDenied):
            deactivate_customer_account(user=self.shop)
        self.shop.refresh_from_db()
        self.assertTrue(self.shop.is_active)


class ThrottleServiceTests(TestCase):
    def test_identifier_is_hashed_and_fixed_window_limits_attempts(self):
        now = timezone.now()
        self.assertTrue(consume_password_reset_attempt(
            kind="email", identifier="Customer@Example.com", limit=1,
            window_seconds=900, at=now,
        ))
        self.assertFalse(consume_password_reset_attempt(
            kind="email", identifier="customer@example.com", limit=1,
            window_seconds=900, at=now + timedelta(seconds=899),
        ))
        self.assertTrue(consume_password_reset_attempt(
            kind="email", identifier="customer@example.com", limit=1,
            window_seconds=900, at=now + timedelta(seconds=901),
        ))
        counter = PasswordResetThrottle.objects.get()
        self.assertEqual(counter.attempt_count, 1)
        self.assertEqual(len(counter.key_hash), 64)
        self.assertNotIn("customer@example.com", counter.key_hash)

    def test_successful_login_refunds_only_its_reserved_allowance(self):
        now = timezone.now()
        self.assertTrue(consume_login_attempt(
            kind="account", identifier="customer@example.com", limit=1,
            window_seconds=900, at=now,
        ))
        self.assertFalse(consume_login_attempt(
            kind="account", identifier="customer@example.com", limit=1,
            window_seconds=900, at=now,
        ))
        self.assertTrue(consume_login_attempt(
            kind="account", identifier="other@example.com", limit=1,
            window_seconds=900, at=now,
        ))
        refund_login_attempt(kind="account", identifier="customer@example.com")
        self.assertEqual(
            sorted(PasswordResetThrottle.objects.values_list("attempt_count", flat=True)),
            [0, 1],
        )
        self.assertTrue(consume_login_attempt(
            kind="account", identifier="customer@example.com", limit=1,
            window_seconds=900, at=now,
        ))


class ClientIpTests(SimpleTestCase):
    @override_settings(PASSWORD_RESET_TRUSTED_PROXY_IPS=["127.0.0.1"])
    def test_proxy_header_is_used_only_for_trusted_peer(self):
        spoofed = SimpleNamespace(META={
            "REMOTE_ADDR": "203.0.113.9",
            "HTTP_X_FORWARDED_FOR": "198.51.100.7",
        })
        trusted = SimpleNamespace(META={
            "REMOTE_ADDR": "127.0.0.1",
            "HTTP_X_FORWARDED_FOR": "198.51.100.7, 192.0.2.4",
        })
        self.assertEqual(trusted_client_ip(spoofed), "203.0.113.9")
        self.assertEqual(trusted_client_ip(trusted), "192.0.2.4")

    def test_invalid_client_ip_gets_nonidentifying_fallback(self):
        self.assertEqual(
            trusted_client_ip(SimpleNamespace(META={"REMOTE_ADDR": "bad-ip"})), "unknown",
        )


class StoreMembershipPermissionTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.manager = users.objects.create_user(username="manager", password="test-only")
        self.staff = users.objects.create_user(username="staff", password="test-only")
        self.admin = users.objects.create_user(
            username="admin-without-membership", password="test-only", is_staff=True,
        )
        self.chain = Chain.objects.create(name="Chain A")
        self.other_chain = Chain.objects.create(name="Chain B")
        self.north = Branch.objects.create(chain=self.chain, name="North", address="N", store_code="TEST-N", partner_type="test")
        self.south = Branch.objects.create(chain=self.chain, name="South", address="S", store_code="TEST-S", partner_type="test")
        self.unrelated = Branch.objects.create(
            chain=self.other_chain, name="Unrelated", address="U", store_code="TEST-U", partner_type="test",
        )
        Membership.objects.create(user=self.manager, chain=self.chain, permission_role="manager")
        Membership.objects.create(user=self.staff, chain=self.chain, branch=self.north, permission_role="staff")

    def test_chain_manager_sees_both_branches_only_in_own_chain(self):
        self.assertEqual(
            set(branches_for_user(self.manager).values_list("pk", flat=True)),
            {self.north.pk, self.south.pk},
        )
        self.assertTrue(can_manage_branch(self.manager, self.south))
        self.assertFalse(can_manage_branch(self.manager, self.unrelated))

    def test_branch_member_cannot_manage_other_branch(self):
        self.assertTrue(can_manage_branch(self.staff, self.north))
        self.assertFalse(can_manage_branch(self.staff, self.south))
        self.assertEqual(
            list(branches_for_user(self.staff).values_list("pk", flat=True)), [self.north.pk],
        )

    def test_legacy_missing_role_does_not_grant_branch_access(self):
        Membership.objects.filter(user=self.staff).update(permission_role=None)
        self.assertFalse(memberships_for_user(self.staff).exists())
        self.assertFalse(branches_for_user(self.staff).exists())
        self.assertFalse(can_manage_branch(self.staff, self.north))

    def test_admin_flag_alone_does_not_grant_store_permission(self):
        self.assertFalse(can_manage_branch(self.admin, self.north))
        self.assertFalse(branches_for_user(self.admin).exists())

    def test_inactive_and_anonymous_users_have_no_membership_access(self):
        self.staff.is_active = False
        self.staff.save(update_fields=["is_active"])
        self.assertFalse(memberships_for_user(self.staff).exists())
        self.assertFalse(can_manage_branch(self.staff, self.north))
        self.assertFalse(memberships_for_user(AnonymousUser()).exists())
        self.assertFalse(can_manage_branch(AnonymousUser(), self.north))

    def test_inactive_membership_does_not_grant_branch_access(self):
        Membership.objects.filter(user=self.staff, branch=self.north).update(active=False)
        self.assertFalse(memberships_for_user(self.staff).exists())
        self.assertFalse(can_manage_branch(self.staff, self.north))


class SocialIdentitySchemaTests(TestCase):
    def test_provider_subject_is_unique_across_users(self):
        users = get_user_model()
        first = users.objects.create_user(username='social-first')
        second = users.objects.create_user(username='social-second')
        SocialIdentity.objects.create(user=first, provider='google', provider_subject='subject-1')
        with self.assertRaises(IntegrityError), transaction.atomic():
            SocialIdentity.objects.create(user=second, provider='google', provider_subject='subject-1')
        self.assertEqual(SocialIdentity.objects.count(), 1)


class CustomerEmailIntegrityTests(TestCase):
    def test_legacy_blank_emails_survive_and_nonempty_emails_are_unique_ci(self):
        users = get_user_model()
        users.objects.create_user(username='legacy-one', email='')
        users.objects.create_user(username='legacy-two', email='')
        users.objects.create_user(username='named-one', email='Member@Example.test')
        with self.assertRaises(IntegrityError), transaction.atomic():
            users.objects.create_user(username='named-two', email='member@example.test')
        self.assertEqual(users.objects.filter(email='').count(), 2)

    def test_registration_normalizes_and_validates_email(self):
        user = create_customer_account(email='  Member@Example.test  ', password='long-test-password-123')
        self.assertEqual((user.email, user.username), ('member@example.test', 'member@example.test'))
        self.assertEqual(user.profile.role, 'customer')
        with self.assertRaises(ValidationError):
            create_customer_account(email='MEMBER@example.test', password='long-test-password-123')
        with self.assertRaises(ValidationError):
            create_customer_account(email=' ', password='long-test-password-123')
        with self.assertRaises(ValidationError):
            create_customer_account(email='invalid-address', password='long-test-password-123')

    def test_profile_update_rejects_case_insensitive_duplicate_email(self):
        first = create_customer_account(email='first@example.test', password='long-test-password-123')
        create_customer_account(email='second@example.test', password='long-test-password-123')
        with self.assertRaises(ValidationError):
            update_customer_profile(
                user=first, family='A', given='B', family_kana='エー', given_kana='ビー',
                email='SECOND@EXAMPLE.TEST',
            )
        first.refresh_from_db()
        self.assertEqual(first.email, 'first@example.test')
