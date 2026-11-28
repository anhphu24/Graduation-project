"""Idempotent fictional data for the isolated local PostgreSQL database only."""

import uuid
from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.models import ProductImage, ProductMaster, StoreLot
from accounts.models import Profile
from coupons.models import AuditLog, CouponRedemption, CouponTargetProduct, CouponTemplate, CustomerCoupon, RedemptionItem
from recipes.models import Recipe, RecipeIngredient, RecipeSet, RecipeSetItem, RecipeStep, SavedRecipe
from stores.models import Branch, Chain, Membership, TimeSaleWindow


class Command(BaseCommand):
    help = 'Seed fictional Phase 2 supermarket data in the isolated local PostgreSQL database.'

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        if (settings.SETTINGS_MODULE != 'config.settings_greenfield'
                or db['ENGINE'] != 'django.db.backends.postgresql'
                or db['NAME'] != 'food_rescue_phase2_dev'
                or db['HOST'] not in {'127.0.0.1', 'localhost'}
                or db['PORT'] != '5432'):
            raise CommandError('Seed is restricted to the isolated Phase 2 local PostgreSQL database.')
        self.seed()

    @transaction.atomic
    def seed(self):
        user_model = get_user_model()
        customer, customer_created = user_model.objects.get_or_create(
            username='demo_customer_phase2', defaults={'email': 'demo.customer@example.test'}
        )
        staff, staff_created = user_model.objects.get_or_create(
            username='demo_staff_phase2', defaults={'email': 'demo.staff@example.test'}
        )
        for user, created in ((customer, customer_created), (staff, staff_created)):
            if created:
                user.set_unusable_password()
                user.save(update_fields=['password'])
        Profile.objects.get_or_create(user=customer, defaults={'role': 'customer'})
        Profile.objects.get_or_create(user=staff, defaults={'role': 'shop'})
        chain, _ = Chain.objects.get_or_create(name='青空マート（架空）')
        shibuya, _ = Branch.objects.get_or_create(
            chain=chain, name='渋谷店（架空）',
            defaults={'address': '東京都渋谷区・架空住所', 'store_code': 'DEMO-SHIBUYA', 'partner_type': 'supermarket'},
        )
        shinjuku, _ = Branch.objects.get_or_create(
            chain=chain, name='新宿店（架空）',
            defaults={'address': '東京都新宿区・架空住所', 'store_code': 'DEMO-SHINJUKU', 'partner_type': 'supermarket'},
        )
        Membership.objects.get_or_create(
            user=staff, chain=chain, branch=shibuya, defaults={'permission_role': 'staff'}
        )
        TimeSaleWindow.objects.get_or_create(
            branch=shibuya, position=1,
            defaults={'label': '夕方', 'start_time': time(16), 'end_time': time(19), 'active': True},
        )
        products = []
        for name, category, storage, stock_unit, weight in [
            ('トマト', '野菜', ProductMaster.Storage.AMBIENT, '個', Decimal('200.00')),
            ('木綿豆腐', '豆腐', ProductMaster.Storage.CHILLED, '丁', Decimal('300.00')),
            ('食パン', 'パン', ProductMaster.Storage.AMBIENT, '袋', Decimal('400.00')),
        ]:
            product, _ = ProductMaster.objects.get_or_create(
                chain=chain, name=name,
                defaults={'category': category, 'storage': storage, 'stock_unit': stock_unit,
                          'net_weight_grams': weight},
            )
            products.append(product)
        ProductImage.objects.get_or_create(
            product=products[0], storage_key='demo/products/tomato.jpg',
            defaults={'content_type': 'image/jpeg', 'alt_text': 'トマトの参考画像（架空）'}
        )
        today = timezone.localdate()
        lots = []
        for branch in (shibuya, shinjuku):
            for idx, product in enumerate(products):
                lot, _ = StoreLot.objects.get_or_create(
                    branch=branch, lot_code=f'DEMO-{branch.pk}-{idx+1}',
                    defaults={'product': product, 'quantity': 8 + idx, 'regular_price': Decimal('250.00'),
                              'sale_price': Decimal('180.00'), 'expiry_date': today + timedelta(days=2+idx),
                              'date_kind': StoreLot.DateKind.BEST_BEFORE,
                              'waste_reduction_eligible': True}
                )
                lots.append(lot)
        recipe, _ = Recipe.objects.get_or_create(
            title='トマトと豆腐のサラダ（架空）',
            defaults={'description': 'デモ用の簡単な献立', 'instructions': '食材を切って盛り付ける。',
                      'source': Recipe.Source.AI, 'generated_at': timezone.now()}
        )
        RecipeStep.objects.get_or_create(
            recipe=recipe, step_number=1,
            defaults={'title': '食材を準備する', 'description': 'トマトと豆腐を用意する。'},
        )
        SavedRecipe.objects.get_or_create(customer=customer, recipe=recipe)
        for product in products[:2]:
            RecipeIngredient.objects.get_or_create(
                recipe=recipe, product=product,
                defaults={'quantity_label': '1個', 'ingredient_role': 'ingredient'},
            )
        recipe_set, _ = RecipeSet.objects.get_or_create(customer=customer, branch=shibuya, recipe=recipe)
        for lot in lots[:2]:
            RecipeSetItem.objects.get_or_create(
                recipe_set=recipe_set, lot=lot,
                defaults={
                    'product_name_snapshot': lot.product.name,
                    'regular_price_snapshot': lot.regular_price,
                    'sale_price_snapshot': lot.sale_price,
                },
            )
        CouponTemplate.objects.get_or_create(
            branch=shibuya, title='店頭限定 50円引き（架空）',
            defaults={'code': 'DEMO-50', 'terms': '対象商品を店頭で購入する際に使用。予約・取り置きなし。',
                      'discount_kind': CouponTemplate.DiscountKind.YEN,
                      'discount_value': Decimal('50.00'),
                      'valid_from': timezone.now() - timedelta(days=1),
                      'valid_until': timezone.now() + timedelta(days=7)}
        )
        now = timezone.now()
        demo_template, _ = CouponTemplate.objects.get_or_create(
            branch=shibuya, code='DEMO-RECIPE-SET',
            defaults={
                'title': 'レシピセット 50円引き（架空）',
                'terms': '対象の食材をレジで確認して利用する。',
                'discount_kind': CouponTemplate.DiscountKind.YEN,
                'discount_value': Decimal('50.00'),
                'valid_from': now - timedelta(days=1),
                'valid_until': now + timedelta(days=7),
                'recipe': recipe,
                'min_required_items': 2,
            },
        )
        for position, product in enumerate(products[:2], start=1):
            CouponTargetProduct.objects.get_or_create(
                template=demo_template, product=product,
                defaults={'required_quantity': 1, 'required': True, 'position': position},
            )
        if demo_template.valid_until > now:
            coupon, _ = CustomerCoupon.objects.get_or_create(
                template=demo_template, customer=customer,
                defaults={
                    'branch': shibuya, 'chain_name': chain.name, 'branch_name': shibuya.name,
                    'title': demo_template.title, 'terms': demo_template.terms,
                    'discount_kind': demo_template.discount_kind,
                    'discount_value': demo_template.discount_value,
                    'issued_at': now, 'expires_at': demo_template.valid_until,
                    'recipe_set': recipe_set, 'min_required_items_snapshot': 2,
                    'eligibility_snapshot': {'product_ids': [product.pk for product in products[:2]]},
                },
            )
            AuditLog.objects.get_or_create(
                action=AuditLog.Action.ISSUE, actor=customer, branch=shibuya, coupon=coupon,
                defaults={'details': {'source': 'demo_seed'}},
            )
            redemption, _ = CouponRedemption.objects.get_or_create(
                coupon=coupon,
                defaults={
                    'branch': shibuya, 'staff': staff,
                    'request_key': uuid.uuid5(uuid.NAMESPACE_DNS, 'food-rescue-demo-redemption'),
                    'redeemed_at': now, 'verified_at': now,
                    'applied_discount_amount': demo_template.discount_value,
                },
            )
            for item in recipe_set.items.select_related('lot__product'):
                RedemptionItem.objects.get_or_create(
                    redemption=redemption, recipe_set_item=item,
                    defaults={
                        'verified_quantity': item.quantity,
                        'confirmed_unit_price': item.lot.sale_price,
                        'unit_weight_grams_snapshot': item.lot.product.net_weight_grams,
                        'waste_reduction_eligible_snapshot': bool(
                            item.lot.waste_reduction_eligible and item.lot.product.net_weight_grams
                        ),
                    },
                )
            AuditLog.objects.get_or_create(
                action=AuditLog.Action.REDEEM, actor=staff, branch=shibuya, coupon=coupon,
                defaults={'details': {'source': 'demo_seed'}},
            )
        self.stdout.write(self.style.SUCCESS('Seeded the fictional customer-to-cashier recipe-set flow.'))
