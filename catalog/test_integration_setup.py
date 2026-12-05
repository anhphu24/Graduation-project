"""Integration setup guards; these tests never create a persistent database."""

import json
import os
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from catalog.models import ProductMaster, StoreLot
from stores.models import Branch, Membership

from .management.commands.provision_integration_accounts import (
    ACCOUNT_EMAILS, Command as ProvisionCommand, load_passwords, validate_target,
)
from .management.commands.seed_phase2 import Command as SeedCommand


class IntegrationSetupGuardTests(SimpleTestCase):
    def test_provision_rejects_existing_application_database(self):
        with patch.dict(os.environ, {
            'FOOD_RESCUE_DB_TARGET': 'phase2_dev',
            'FOOD_RESCUE_PG_NAME': 'food_rescue_phase2_dev',
        }):
            with self.assertRaises(CommandError):
                validate_target()

    def test_provision_accepts_only_exact_named_local_target(self):
        with patch.dict(os.environ, {'FOOD_RESCUE_DB_TARGET': 'integration_dev'}):
            with patch.dict(settings.DATABASES['default'], {'NAME': 'food_rescue_integration_dev'}):
                validate_target()
            with patch.dict(settings.DATABASES['default'], {'NAME': 'food_rescue_phase2_dev'}):
                with self.assertRaises(CommandError):
                    validate_target()

    def test_password_file_requires_all_roles_and_strong_values(self):
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / 'credentials.json'
            with patch.dict(os.environ, {'FOOD_RESCUE_INTEGRATION_CREDENTIALS_FILE': str(location)}):
                location.write_text(json.dumps({'customer': 'weak'}), encoding='utf-8')
                with self.assertRaises(CommandError):
                    load_passwords()
                passwords = {role: f'Unique-Strong-{role}-Secret-2026!'
                             for role in ('customer', 'manager', 'editor', 'staff')}
                location.write_text(json.dumps(passwords), encoding='utf-8')
                self.assertEqual(load_passwords(), passwords)


class IntegrationAccountTests(TestCase):
    def test_seed_restores_demo_recipe_stock_without_changing_expired_lots(self):
        SeedCommand().seed()
        tomato = ProductMaster.objects.get(name='トマト')
        branch = Branch.objects.get(name='渋谷店（架空）')
        original = StoreLot.objects.get(branch=branch, lot_code=f'DEMO-{branch.pk}-1')
        expired = timezone.localdate() - timedelta(days=1)
        StoreLot.objects.filter(pk=original.pk).update(expiry_date=expired)

        SeedCommand().seed()
        self.assertEqual(StoreLot.objects.get(pk=original.pk).expiry_date, expired)
        current_count = StoreLot.objects.filter(
            branch=original.branch, product=tomato, active=True,
            quantity__gt=0, expiry_date__gte=timezone.localdate(),
        ).count()
        self.assertEqual(current_count, 1)
        SeedCommand().seed()
        self.assertEqual(StoreLot.objects.filter(
            branch=original.branch, product=tomato, active=True,
            quantity__gt=0, expiry_date__gte=timezone.localdate(),
        ).count(), current_count)

    def test_provision_creates_four_roles_once_without_changing_passwords(self):
        SeedCommand().seed()
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / 'credentials.json'
            passwords = {role: f'Unique-Strong-{role}-Secret-2026!'
                         for role in ACCOUNT_EMAILS}
            location.write_text(json.dumps(passwords), encoding='utf-8')
            with patch.dict(os.environ, {
                'FOOD_RESCUE_DB_TARGET': 'integration_dev',
                'FOOD_RESCUE_INTEGRATION_CREDENTIALS_FILE': str(location),
            }), patch.dict(settings.DATABASES['default'], {'NAME': 'food_rescue_integration_dev'}):
                ProvisionCommand().handle()
                with self.assertRaises(CommandError):
                    ProvisionCommand().handle()

        for role, email in ACCOUNT_EMAILS.items():
            user = get_user_model().objects.get(username=email)
            self.assertTrue(user.check_password(passwords[role]))
            self.assertEqual(user.profile.role, 'customer' if role == 'customer' else 'shop')
            if role != 'customer':
                membership = Membership.objects.get(user=user)
                self.assertTrue(membership.active)
                self.assertEqual(membership.permission_role, role)
                if role == 'manager':
                    self.assertIsNone(membership.branch_id)
                else:
                    self.assertIsNotNone(membership.branch_id)
