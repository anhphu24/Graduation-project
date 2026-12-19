"""Integration setup guards; these tests never create a persistent database."""

import json
import os
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from catalog.models import ProductMaster, StockMovement, StoreLot
from coupons.models import CouponRedemption, CouponTargetProduct, CouponTemplate, RedemptionItem
from recipes.models import Recipe, RecipeIngredient, RecipeStep
from stores.models import Branch, Chain, Membership

from .management.commands.provision_integration_accounts import (
    ACCOUNT_EMAILS, Command as ProvisionCommand, load_passwords, validate_target,
)
from .management.commands.seed_phase2 import (
    Command as SeedCommand, DEMO_CO2_FACTOR_KG_PER_KG, DEMO_RECIPES, SECOND_CHAIN_RECIPES,
)


class IntegrationSetupGuardTests(SimpleTestCase):
    def test_seed_command_rejects_phase2_application_database(self):
        with patch.dict(os.environ, {'FOOD_RESCUE_DB_TARGET': 'phase2_dev'}):
            with patch.dict(settings.DATABASES['default'], {'NAME': 'food_rescue_phase2_dev'}):
                with patch.object(SeedCommand, 'seed') as seed:
                    with self.assertRaises(CommandError):
                        SeedCommand().handle()
                    seed.assert_not_called()

    def test_seed_command_accepts_only_integration_database(self):
        with patch.dict(os.environ, {'FOOD_RESCUE_DB_TARGET': 'integration_dev'}):
            with patch.dict(settings.DATABASES['default'], {'NAME': 'food_rescue_integration_dev'}):
                with patch.object(SeedCommand, 'seed') as seed:
                    SeedCommand().handle()
                    seed.assert_called_once_with()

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
    def test_extended_seed_is_complete_idempotent_and_preserves_redemptions(self):
        SeedCommand().seed()
        chains = Chain.objects.filter(name__in=('青空マート（架空）', 'みどり食品館（架空）'))
        branches = Branch.objects.filter(chain__in=chains)
        recipe_titles = ['トマトと豆腐のサラダ（架空）'] + [
            f'{title}（架空）' for title, _ in (*DEMO_RECIPES, *SECOND_CHAIN_RECIPES)
        ]
        self.assertEqual(ProductMaster.objects.filter(chain__in=chains).count(), 40)
        self.assertEqual(Recipe.objects.filter(title__in=recipe_titles, is_customer_approved=True).count(), 13)
        self.assertEqual(branches.count(), 3)
        self.assertEqual(
            set(chains.values_list('co2_factor_kg_per_kg', flat=True)),
            {DEMO_CO2_FACTOR_KG_PER_KG},
        )
        self.assertEqual(CouponRedemption.objects.filter(coupon__customer__username='demo_customer_phase2').count(), 1)
        self.assertEqual(CouponTemplate.objects.filter(code__startswith='DEMO33-').count(), 6)
        for recipe in Recipe.objects.filter(title__endswith='（架空）'):
            self.assertGreaterEqual(RecipeIngredient.objects.filter(recipe=recipe).count(), 2)
            self.assertGreaterEqual(RecipeStep.objects.filter(recipe=recipe).count(), 1)
        for recipe in Recipe.objects.filter(title__in=[f'{title}（架空）' for title, _ in
                                                         (*DEMO_RECIPES, *SECOND_CHAIN_RECIPES)]):
            self.assertEqual(RecipeStep.objects.filter(recipe=recipe).count(), 3)
            self.assertNotIn('手順に沿って調理する', recipe.instructions)
        for template in CouponTemplate.objects.filter(code__startswith='DEMO33-'):
            self.assertEqual(CouponTargetProduct.objects.filter(template=template, required=True).count(), 3)

        counts = (ProductMaster.objects.count(), StoreLot.objects.count(), Recipe.objects.count(),
                  RecipeStep.objects.count(), CouponTemplate.objects.count(), CouponRedemption.objects.count())
        custom_chain = chains.get(name='青空マート（架空）')
        custom_chain.co2_factor_kg_per_kg = Decimal('3.0000')
        custom_chain.save(update_fields=['co2_factor_kg_per_kg'])
        SeedCommand().seed()
        custom_chain.refresh_from_db()
        self.assertEqual(custom_chain.co2_factor_kg_per_kg, Decimal('3.0000'))
        self.assertEqual(
            counts,
            (ProductMaster.objects.count(), StoreLot.objects.count(), Recipe.objects.count(),
             RecipeStep.objects.count(), CouponTemplate.objects.count(), CouponRedemption.objects.count()),
        )

        # Rerunning the seed must not redeem an existing coupon whose test redemption was removed.
        StockMovement.objects.all().delete()
        RedemptionItem.objects.all().delete()
        CouponRedemption.objects.all().delete()
        SeedCommand().seed()
        self.assertEqual(CouponRedemption.objects.count(), 0)

    def test_missing_demo_jan_requires_historical_seed_provenance(self):
        command = SeedCommand()
        command.seed()
        product = ProductMaster.objects.get(name='にんじん')
        jan = product.jan
        self.assertEqual(sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(jan)) % 10, 0)
        ProductMaster.objects.filter(pk=product.pk).update(jan=None)
        command.complete_catalogue()
        product.refresh_from_db()
        self.assertIsNone(product.jan)
        lot = StoreLot.objects.filter(product=product).first()
        StoreLot.objects.filter(pk=lot.pk).update(lot_code='DEMO33-01-20261201')
        command.complete_catalogue(write=False)
        product.refresh_from_db()
        self.assertIsNone(product.jan)
        command.complete_catalogue()
        command.complete_catalogue()
        product.refresh_from_db()
        self.assertEqual(product.jan, jan)

    def test_seed_bread_checksum_fix_preserves_existing_identifiers_on_collision(self):
        cmd = SeedCommand()
        cmd.seed()
        bread = ProductMaster.objects.get(name='食パン')
        self.assertEqual(bread.jan, '4901234567917')
        ProductMaster.objects.filter(pk=bread.pk).update(jan='4901234567919')
        other = ProductMaster.objects.create(chain=bread.chain, name='Manual bread',
                                             stock_unit='個', jan='4901234567917')
        cmd.complete_catalogue()
        bread.refresh_from_db()
        self.assertEqual(bread.jan, '4901234567919')
        other.refresh_from_db()
        self.assertEqual(other.jan, '4901234567917')
        other.delete()
        cmd.complete_catalogue(write=False)
        bread.refresh_from_db()
        self.assertEqual(bread.jan, '4901234567919')
        cmd.complete_catalogue()
        bread.refresh_from_db()
        self.assertEqual(bread.jan, '4901234567917')

    def test_demo_labels_are_filled_only_on_verified_fictional_records(self):
        cmd = SeedCommand()
        cmd.seed()
        self.assertEqual(ProductMaster.objects.filter(origin__contains='デモ用架空データ',
                                                     description__contains='デモ用架空データ').count(), 40)
        branch = Branch.objects.get(store_code='DEMO-SHIBUYA')
        self.assertEqual(branch.open_time.hour, 9)
        self.assertEqual(branch.close_time.hour, 22)
        self.assertEqual(branch.phone, '03-XXXX-0001')
        branch.phone = None
        branch.address = ''
        branch.save(update_fields=['phone', 'address'])
        bread = ProductMaster.objects.get(name='食パン')
        self.assertEqual(bread.spec, '1袋あたり 400 g')
        self.assertIn('製造地', bread.origin)
        ProductMaster.objects.filter(pk=bread.pk).update(origin=None, description='担当者入力')
        manual = ProductMaster.objects.create(chain=bread.chain, name='食パン', stock_unit='袋')
        cmd.complete_catalogue(write=False)
        bread.refresh_from_db()
        branch.refresh_from_db()
        self.assertIsNone(bread.origin)
        self.assertIsNone(branch.phone)
        self.assertEqual(branch.address, '')
        cmd.complete_catalogue()
        bread.refresh_from_db()
        branch.refresh_from_db()
        manual.refresh_from_db()
        self.assertIn('製造地', bread.origin)
        self.assertEqual(bread.description, '担当者入力')
        self.assertEqual(branch.phone, '03-XXXX-0001')
        self.assertEqual(branch.address, '東京都渋谷区・架空住所')
        self.assertIsNone(manual.origin)
        self.assertEqual(manual.description, '')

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

    def test_seed_replenishes_all_demo_branches_without_rewriting_history(self):
        SeedCommand().seed()
        self.assertTrue(StoreLot.objects.filter(lot_code='DEMO-EXAMPLE-EXPIRED', expiry_date__lt=timezone.localdate()).exists())
        self.assertTrue(StoreLot.objects.filter(lot_code='DEMO-EXAMPLE-EMPTY', quantity=0).exists())
        original_ids = set(StoreLot.objects.values_list('pk', flat=True))
        original_count = len(original_ids)
        redemption_count = CouponRedemption.objects.count()
        expired = timezone.localdate() - timedelta(days=1)
        StoreLot.objects.filter(pk__in=original_ids).update(expiry_date=expired)

        manual = ProductMaster.objects.create(name='にんじん', chain=Branch.objects.get(store_code='DEMO-SHIBUYA').chain, stock_unit='個')
        self.assertEqual(SeedCommand().refresh_demo_lots(write=False), 72)
        self.assertEqual(StoreLot.objects.count(), original_count)
        self.assertEqual(SeedCommand().refresh_demo_lots(write=True), 72)
        self.assertFalse(StoreLot.objects.filter(product=manual).exists())
        self.assertEqual(StoreLot.objects.filter(pk__in=original_ids,
                                                 expiry_date=expired).count(), original_count)
        self.assertEqual(CouponRedemption.objects.count(), redemption_count)
        for code, expected in (('DEMO-SHIBUYA', 32), ('DEMO-SHINJUKU', 32),
                               ('DEMO-YOKOHAMA', 8)):
            branch = Branch.objects.get(store_code=code)
            current = StoreLot.objects.filter(
                branch=branch, active=True, quantity__gt=0,
                expiry_date__gte=timezone.localdate(),
            )
            self.assertEqual(current.count(), expected)
        self.assertEqual(StoreLot.objects.count(), original_count + 72)
        SeedCommand().seed()
        self.assertEqual(StoreLot.objects.count(), original_count + 72)
        self.assertEqual(CouponRedemption.objects.count(), redemption_count)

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
