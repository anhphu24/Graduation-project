"""Idempotent fictional data for the isolated local PostgreSQL database only."""

import uuid
import os
from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.models import ProductImage, ProductMaster, StoreLot
from accounts.models import Profile
from coupons.api_services import issue_recipe_set_coupon, redeem_verified_coupon
from coupons.models import CouponTargetProduct, CouponTemplate, CouponRedemption
from recipes.models import Recipe, RecipeIngredient, RecipeSet, RecipeSetItem, RecipeStep, SavedRecipe
from stores.models import Branch, Chain, Membership, TimeSaleWindow


# Fictional, source-controlled catalogue. Product names are stable seed keys within a chain.
# Prices are tax-inclusive StoreLot selling prices; no external image rights are assumed.
DEMO_PRODUCTS = (
    ('にんじん', '野菜', '個', 150, 128), ('玉ねぎ', '野菜', '個', 200, 118),
    ('じゃがいも', '野菜', '個', 180, 138), ('キャベツ', '野菜', '玉', 900, 248),
    ('レタス', '野菜', '玉', 400, 198), ('きゅうり', '野菜', '本', 100, 98),
    ('ほうれん草', '野菜', '袋', 200, 178), ('小松菜', '野菜', '袋', 200, 158),
    ('大根', '野菜', '本', 900, 198), ('長ねぎ', '野菜', '本', 150, 138),
    ('なす', '野菜', '本', 120, 128), ('ピーマン', '野菜', '袋', 150, 158),
    ('しめじ', 'きのこ', '袋', 100, 128), ('えのき', 'きのこ', '袋', 200, 98),
    ('生しいたけ', 'きのこ', '袋', 100, 198), ('鶏むね肉', '精肉', 'パック', 300, 398),
    ('豚こま切れ肉', '精肉', 'パック', 250, 498), ('合いびき肉', '精肉', 'パック', 250, 548),
    ('卵', '卵', 'パック', 600, 258), ('牛乳', '乳製品', '本', 1000, 238),
    ('プレーンヨーグルト', '乳製品', '個', 400, 198), ('スライスチーズ', '乳製品', '袋', 120, 228),
    ('油揚げ', '豆腐', '袋', 100, 118), ('絹ごし豆腐', '豆腐', '丁', 300, 108),
    ('納豆', '豆腐', 'パック', 120, 108), ('鮭切り身', '鮮魚', 'パック', 200, 398),
    ('さば切り身', '鮮魚', 'パック', 200, 328), ('うどん', '麺', '袋', 200, 98),
    ('バナナ', '果物', '袋', 400, 198),
)

SECOND_CHAIN_PRODUCTS = (
    ('ブロッコリー', '野菜', '株', 300, 228), ('かぼちゃ', '野菜', 'カット', 400, 248),
    ('白菜', '野菜', 'カット', 500, 178), ('もやし', '野菜', '袋', 200, 48),
    ('鶏もも肉', '精肉', 'パック', 300, 498), ('厚揚げ', '豆腐', 'パック', 200, 158),
    ('舞茸', 'きのこ', '袋', 100, 158), ('ツナ缶', '加工食品', '缶', 70, 168),
)

# One list entry is one complete, approved editorial recipe with ordered ingredients.
DEMO_RECIPES = (
    ('野菜たっぷり卵スープ', ('にんじん', '玉ねぎ', '卵')),
    ('鶏肉とじゃがいもの煮物', ('鶏むね肉', 'じゃがいも', 'にんじん')),
    ('豚肉とキャベツの炒め物', ('豚こま切れ肉', 'キャベツ', 'ピーマン')),
    ('ほうれん草としめじのソテー', ('ほうれん草', 'しめじ', '卵')),
    ('小松菜と油揚げの煮びたし', ('小松菜', '油揚げ', '長ねぎ')),
    ('なすとひき肉の炒め物', ('なす', '合いびき肉', '玉ねぎ')),
    ('鮭ときのこの包み焼き', ('鮭切り身', 'しめじ', 'えのき')),
    ('さばと大根の煮付け', ('さば切り身', '大根', '長ねぎ')),
    ('レタスとチーズのサラダ', ('レタス', 'きゅうり', 'スライスチーズ')),
)

SECOND_CHAIN_RECIPES = (
    ('鶏肉とブロッコリーの温サラダ', ('鶏もも肉', 'ブロッコリー', 'かぼちゃ')),
    ('厚揚げと白菜の煮物', ('厚揚げ', '白菜', '舞茸')),
    ('ツナともやしの炒め物', ('ツナ缶', 'もやし', 'ブロッコリー')),
)

RECIPE_STEPS = {
    '野菜たっぷり卵スープ': (
        ('下ごしらえ', 'にんじんと玉ねぎを薄く切り、卵を溶く。'),
        ('煮る', '鍋でにんじんと玉ねぎをやわらかく煮る。'),
        ('仕上げ', '溶き卵を回し入れ、火が通ったら器に注ぐ。'),
    ),
    '鶏肉とじゃがいもの煮物': (
        ('下ごしらえ', '鶏むね肉、じゃがいも、にんじんを一口大に切る。'),
        ('煮る', '鍋で鶏肉と野菜を煮て、鶏肉の中まで火を通す。'),
        ('仕上げ', 'じゃがいもがやわらかくなったら器に盛る。'),
    ),
    '豚肉とキャベツの炒め物': (
        ('下ごしらえ', 'キャベツとピーマンを切り、豚肉を食べやすく分ける。'),
        ('炒める', '豚肉を炒めて中まで火を通し、野菜を加える。'),
        ('仕上げ', '野菜がしんなりしたら器に盛る。'),
    ),
    'ほうれん草としめじのソテー': (
        ('下ごしらえ', 'ほうれん草を洗って切り、しめじをほぐして卵を溶く。'),
        ('炒める', 'しめじとほうれん草を炒め、溶き卵を加える。'),
        ('仕上げ', '卵に火が通ったら器に盛る。'),
    ),
    '小松菜と油揚げの煮びたし': (
        ('下ごしらえ', '小松菜と長ねぎを切り、油揚げを細切りにする。'),
        ('煮る', '鍋に小松菜、長ねぎ、油揚げを入れて煮る。'),
        ('仕上げ', '小松菜がやわらかくなったら煮汁とともに器に盛る。'),
    ),
    'なすとひき肉の炒め物': (
        ('下ごしらえ', 'なすと玉ねぎを食べやすい大きさに切る。'),
        ('炒める', 'ひき肉を炒めて中まで火を通し、なすと玉ねぎを加える。'),
        ('仕上げ', 'なすがやわらかくなったら器に盛る。'),
    ),
    '鮭ときのこの包み焼き': (
        ('下ごしらえ', 'しめじとえのきをほぐし、鮭とともに包み紙に置く。'),
        ('蒸し焼き', '包み紙を閉じ、フライパンで鮭の中まで火を通す。'),
        ('仕上げ', '包みを開き、鮭の火通りを確認して盛り付ける。'),
    ),
    'さばと大根の煮付け': (
        ('下ごしらえ', '大根を薄く切り、長ねぎを斜め切りにする。'),
        ('煮る', '鍋で大根を先に煮て、さばと長ねぎを加えて火を通す。'),
        ('仕上げ', 'さばの中まで火が通ったら煮汁とともに器に盛る。'),
    ),
    'レタスとチーズのサラダ': (
        ('下ごしらえ', 'レタスときゅうりを洗い、食べやすい大きさに切る。'),
        ('合わせる', 'レタスときゅうりにスライスチーズをちぎって加える。'),
        ('仕上げ', '全体を軽く混ぜて器に盛る。'),
    ),
    '鶏肉とブロッコリーの温サラダ': (
        ('下ごしらえ', '鶏もも肉とかぼちゃを一口大に切り、ブロッコリーを小房に分ける。'),
        ('加熱', '鶏肉に中まで火を通し、かぼちゃとブロッコリーを蒸す。'),
        ('仕上げ', '温かい具材を器に盛り合わせる。'),
    ),
    '厚揚げと白菜の煮物': (
        ('下ごしらえ', '厚揚げと白菜を切り、舞茸をほぐす。'),
        ('煮る', '鍋に厚揚げ、白菜、舞茸を入れて煮る。'),
        ('仕上げ', '白菜がやわらかくなったら煮汁とともに器に盛る。'),
    ),
    'ツナともやしの炒め物': (
        ('下ごしらえ', 'ツナ缶の汁を切り、もやしを洗ってブロッコリーを小房に分ける。'),
        ('炒める', 'ブロッコリーを先に加熱し、ツナともやしを加えて炒める。'),
        ('仕上げ', 'もやしに火が通ったら器に盛る。'),
    ),
}


DEMO_CO2_FACTOR_KG_PER_KG = Decimal('2.12')


class Command(BaseCommand):
    help = 'Seed fictional supermarket data in the isolated integration PostgreSQL database.'

    @staticmethod
    def create_replenishment_lot(*, branch, code, defaults):
        """Use a new code when today's earlier demo lot is no longer sellable."""
        candidate = code
        suffix = 2
        while StoreLot.objects.filter(branch=branch, lot_code=candidate).exists():
            candidate = f'{code}-{suffix:02d}'
            suffix += 1
        return StoreLot.objects.create(branch=branch, lot_code=candidate, **defaults)

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        if (settings.SETTINGS_MODULE != 'config.settings_greenfield'
                or db['ENGINE'] != 'django.db.backends.postgresql'
                or os.environ.get('FOOD_RESCUE_DB_TARGET') != 'integration_dev'
                or db['NAME'] != 'food_rescue_integration_dev'
                or db['HOST'] not in {'127.0.0.1', 'localhost'}
                or db['PORT'] != '5432'):
            raise CommandError('Seed requires the exact local integration PostgreSQL database.')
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
        chain, _ = Chain.objects.get_or_create(
            name='青空マート（架空）',
            defaults={'co2_factor_kg_per_kg': DEMO_CO2_FACTOR_KG_PER_KG},
        )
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
        for name, category, storage, stock_unit, weight, jan in [
            ('トマト', '野菜', ProductMaster.Storage.AMBIENT, '個', Decimal('200.00'), '4901234567894'),
            ('木綿豆腐', '豆腐', ProductMaster.Storage.CHILLED, '丁', Decimal('300.00'), '4901234567900'),
            ('食パン', 'パン', ProductMaster.Storage.AMBIENT, '袋', Decimal('400.00'), '4901234567919'),
        ]:
            product, _ = ProductMaster.objects.get_or_create(
                chain=chain, name=name,
                defaults={'category': category, 'storage': storage, 'stock_unit': stock_unit, 'jan': jan,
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
            for idx, product in enumerate(products[:2]):
                if not StoreLot.objects.filter(
                    branch=branch, product=product, active=True,
                    quantity__gt=0, expiry_date__gte=today,
                ).exists():
                    self.create_replenishment_lot(
                        branch=branch, code=f'DEMO-{branch.pk}-{idx+1}-R{today:%Y%m%d}',
                        defaults={
                            'product': product, 'quantity': 8 + idx,
                            'regular_price': Decimal('250.00'), 'sale_price': Decimal('180.00'),
                            'expiry_date': today + timedelta(days=7),
                            'date_kind': StoreLot.DateKind.BEST_BEFORE,
                            'waste_reduction_eligible': True,
                        },
                    )
        recipe, _ = Recipe.objects.get_or_create(
            title='トマトと豆腐のサラダ（架空）',
            defaults={'description': 'デモ用の簡単な献立', 'instructions': '食材を切って盛り付ける。',
                      'source': Recipe.Source.EDITORIAL, 'is_customer_approved': True,
                      'cook_minutes': 10, 'servings': 2}
        )
        if not recipe.is_customer_approved:
            raise CommandError('The existing demo recipe requires review before coupon issuance.')
        missing_display_fields = []
        if recipe.cook_minutes is None:
            recipe.cook_minutes = 10
            missing_display_fields.append('cook_minutes')
        if recipe.servings is None:
            recipe.servings = 2
            missing_display_fields.append('servings')
        if missing_display_fields:
            recipe.save(update_fields=missing_display_fields)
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
            coupon, coupon_created = issue_recipe_set_coupon(
                customer=customer, template_id=demo_template.pk, recipe_set_id=recipe_set.pk,
            )
            if coupon_created and not CouponRedemption.objects.filter(coupon=coupon).exists():
                redeem_verified_coupon(
                    staff=staff, token=coupon.token, branch_id=shibuya.pk,
                    payload={
                        'request_key': uuid.uuid5(uuid.NAMESPACE_DNS, 'food-rescue-demo-redemption'),
                        'verified_at': timezone.now(), 'applied_discount_amount': demo_template.discount_value,
                        'items': [
                            {'recipe_set_item_id': item.pk, 'verified_quantity': item.quantity,
                             'confirmed_unit_price': item.lot.sale_price}
                            for item in recipe_set.items.select_related('lot').order_by('pk')
                        ],
                    },
                )
        self.seed_extended_catalogue(chain=chain, shibuya=shibuya, shinjuku=shinjuku, today=today)
        self.stdout.write(self.style.SUCCESS('Seeded the fictional customer-to-cashier recipe-set flow.'))

    def seed_extended_catalogue(self, *, chain, shibuya, shinjuku, today):
        """Add discoverable demo data without touching historical lots or purchases."""
        second_chain, _ = Chain.objects.get_or_create(
            name='みどり食品館（架空）',
            defaults={'co2_factor_kg_per_kg': DEMO_CO2_FACTOR_KG_PER_KG},
        )
        yokohama, _ = Branch.objects.get_or_create(
            chain=second_chain, name='横浜店（架空）',
            defaults={'address': '神奈川県横浜市・架空住所', 'store_code': 'DEMO-YOKOHAMA',
                      'partner_type': 'supermarket'},
        )
        groups = (
            (chain, (shibuya, shinjuku), DEMO_PRODUCTS, DEMO_RECIPES),
            (second_chain, (yokohama,), SECOND_CHAIN_PRODUCTS, SECOND_CHAIN_RECIPES),
        )
        for product_chain, branches, product_rows, recipe_rows in groups:
            products = {}
            for index, (name, category, unit, weight, price) in enumerate(product_rows, start=1):
                product, _ = ProductMaster.objects.get_or_create(
                    chain=product_chain, name=name,
                    defaults={'category': category, 'stock_unit': unit,
                              'net_weight_grams': Decimal(weight),
                              'storage': (ProductMaster.Storage.CHILLED
                                          if category in {'精肉', '鮮魚', '乳製品', '豆腐', '卵'}
                                          else ProductMaster.Storage.AMBIENT)},
                )
                products[name] = product
                for branch in branches:
                    # Never revive or alter an expired or depleted historical lot.
                    if not StoreLot.objects.filter(
                        branch=branch, product=product, active=True,
                        quantity__gt=0, expiry_date__gte=today,
                    ).exists():
                        self.create_replenishment_lot(
                            branch=branch, code=f'DEMO33-{index:02d}-{today:%Y%m%d}',
                            defaults={'product': product, 'quantity': 12,
                                      'regular_price': Decimal(price),
                                      'sale_price': Decimal(max(1, price - max(10, price // 5))),
                                      'expiry_date': today + timedelta(days=3 + index % 4),
                                      'date_kind': (StoreLot.DateKind.USE_BY
                                                    if category in {'精肉', '鮮魚', '豆腐'}
                                                    else StoreLot.DateKind.BEST_BEFORE),
                                      'waste_reduction_eligible': True,
                                      'shelf_location': f'{category}売場',
                                      'featured_rank': index if index <= 5 else None},
                        )
            created_recipes = []
            for title, ingredient_names in recipe_rows:
                steps = RECIPE_STEPS[title]
                recipe, _ = Recipe.objects.get_or_create(
                    title=f'{title}（架空）',
                    defaults={'description': f'{title}の簡単な家庭料理です。',
                              'instructions': '\n'.join(description for _, description in steps),
                              'source': Recipe.Source.EDITORIAL,
                              'is_customer_approved': True,
                              'cook_minutes': 20, 'servings': 2,
                              'difficulty': '簡単', 'category_tag': '家庭料理'},
                )
                # An unrelated existing recipe with the same title must be reviewed, not overwritten.
                if not recipe.is_customer_approved:
                    raise CommandError(f'Existing demo recipe is not approved: {recipe.title}')
                created_recipes.append((recipe, ingredient_names))
                for position, name in enumerate(ingredient_names, start=1):
                    product = products[name]
                    RecipeIngredient.objects.get_or_create(
                        recipe=recipe, product=product,
                        defaults={'quantity_label': f'1{product.stock_unit}',
                                  'ingredient_role': 'ingredient', 'sort_order': position},
                    )
                for number, (step_title, description) in enumerate(steps, start=1):
                    RecipeStep.objects.get_or_create(
                        recipe=recipe, step_number=number,
                        defaults={'title': step_title, 'description': description},
                    )
            for branch in branches:
                # Two distinct recipe-linked campaigns per branch make coupon search useful.
                for campaign_number, (recipe, ingredient_names) in enumerate(created_recipes[:2], start=1):
                    template, _ = CouponTemplate.objects.get_or_create(
                        branch=branch, code=f'DEMO33-{campaign_number:02d}',
                        defaults={'title': f'{recipe.title} 50円引き',
                                  'terms': '対象の食材をレジで確認して利用する。',
                                  'discount_kind': CouponTemplate.DiscountKind.YEN,
                                  'discount_value': Decimal('50.00'),
                                  'valid_from': timezone.now() - timedelta(days=1),
                                  'valid_until': timezone.now() + timedelta(days=365),
                                  'recipe': recipe,
                                  'min_required_items': len(ingredient_names)},
                    )
                    for position, name in enumerate(ingredient_names, start=1):
                        CouponTargetProduct.objects.get_or_create(
                            template=template, product=products[name],
                            defaults={'required_quantity': 1, 'required': True,
                                      'position': position},
                        )
