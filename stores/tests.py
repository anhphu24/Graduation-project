"""Database integrity checks for store settings added in Phase 3.0A."""

from datetime import time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Branch, Chain, TimeSaleWindow


class StoreSchemaTests(TestCase):
    def test_new_branch_and_membership_require_design_fields(self):
        chain = Chain.objects.create(name='Chain')
        with self.assertRaises(ValidationError):
            Branch.objects.create(chain=chain, name='Missing code', address='A', partner_type='test')
        branch = Branch.objects.create(
            chain=chain, name='Complete', address='A', store_code='TEST-COMPLETE', partner_type='test'
        )
        staff = get_user_model().objects.create_user(username='test-staff')
        with self.assertRaises(ValidationError):
            branch.memberships.create(user=staff, chain=chain)

    def test_co2_factor_must_be_positive_when_configured(self):
        Chain.objects.create(name='No factor')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Chain.objects.create(name='Invalid factor', co2_factor_kg_per_kg=Decimal('-0.1'))

    def test_store_code_is_unique_and_time_window_has_valid_order(self):
        chain = Chain.objects.create(name='Chain')
        branch = Branch.objects.create(chain=chain, name='A', address='A', store_code='A-001', partner_type='test')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Branch.objects.create(chain=chain, name='B', address='B', store_code='A-001', partner_type='test')
        with self.assertRaises(IntegrityError), transaction.atomic():
            TimeSaleWindow.objects.create(
                branch=branch, label='Invalid', start_time=time(17), end_time=time(16),
                position=1, active=True,
            )
