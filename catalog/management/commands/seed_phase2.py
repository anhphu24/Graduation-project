"""Idempotent fictional data for the isolated local PostgreSQL database only."""

import uuid
import os
from zoneinfo import ZoneInfo
from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.api_services import visible_lots_for_branch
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


# Fictional label examples for the graduation demonstration, not supplier claims.
DEMO_LABELS = {
    'トマト': ('産地：熊本県', '角切りにしてサラダに加えるトマトです。'),
    '木綿豆腐': ('製造地：東京都', '水切りして炒め物や豆腐サラダに使えます。'),
    '食パン': ('製造地：神奈川県', '朝食のトーストやサンドイッチに使える食パンです。'),
    'にんじん': ('産地：北海道', '薄切りにしてスープに、乱切りにして煮物に使えます。'),
    '玉ねぎ': ('産地：北海道', '薄切りにして炒め物や卵スープに加えられます。'),
    'じゃがいも': ('産地：北海道', '一口大に切って煮物や温野菜に使えます。'),
    'キャベツ': ('産地：群馬県', 'ざく切りにして豚肉と炒めるなど、主菜に使えます。'),
    'レタス': ('産地：長野県', '手でちぎってチーズやきゅうりと合わせるサラダ向けです。'),
    'きゅうり': ('産地：宮崎県', '輪切りや細切りにしてサラダに加えられます。'),
    'ほうれん草': ('産地：千葉県', 'おひたしや、しめじと合わせたソテーに使えます。'),
    '小松菜': ('産地：東京都', '油揚げと一緒に煮びたしにできます。'),
    '大根': ('産地：神奈川県', '輪切りにして魚と煮たり、おろして薬味にできます。'),
    '長ねぎ': ('産地：埼玉県', '斜め切りで煮物に、小口切りで薬味に使えます。'),
    'なす': ('産地：高知県', 'ひき肉と合わせた炒め物などに使えます。'),
    'ピーマン': ('産地：茨城県', '細切りにして肉野菜炒めの彩りに使えます。'),
    'しめじ': ('産地：長野県', '小房に分けてソテーや魚の包み焼きに使えます。'),
    'えのき': ('産地：長野県', '食べやすい長さに切って汁物や蒸し料理に使えます。'),
    '生しいたけ': ('産地：岩手県', '薄切りにして炒め物や汁物に加えられます。'),
    '鶏むね肉': ('産地：宮崎県', '一口大に切り、じゃがいもと煮合わせる主菜向けです。'),
    '豚こま切れ肉': ('産地：鹿児島県', 'キャベツやピーマンと合わせて炒め物に使えます。'),
    '合いびき肉': ('加工地：東京都', 'なすの炒め物やハンバーグの材料に使えます。'),
    '卵': ('産地：茨城県', '溶き卵にしてスープや野菜炒めに加えられます。'),
    '牛乳': ('製造地：北海道', 'シチューやポタージュなどの調理にも使えます。'),
    'プレーンヨーグルト': ('製造地：群馬県', '果物と合わせたり、ドレッシングの材料にできます。'),
    'スライスチーズ': ('製造地：北海道', 'トーストにのせたり、サラダにちぎって加えられます。'),
    '油揚げ': ('製造地：東京都', '細切りにして煮びたしやみそ汁に使えます。'),
    '絹ごし豆腐': ('製造地：埼玉県', 'さいの目に切って汁物などに加えられます。'),
    '納豆': ('製造地：茨城県', 'ご飯のほか、うどんの具としても使えます。'),
    '鮭切り身': ('産地：北海道', 'きのこや野菜と一緒に包み焼きにできます。'),
    'さば切り身': ('産地：長崎県', '大根と合わせた煮付けなどの主菜向けです。'),
    'うどん': ('製造地：香川県', '温かい汁うどんや野菜入りの焼きうどんに使えます。'),
    'バナナ': ('産地：フィリピン', '輪切りにしてヨーグルトやトーストと合わせられます。'),
    'ブロッコリー': ('産地：埼玉県', '小房に分けて鶏肉と合わせる温サラダに使えます。'),
    'かぼちゃ': ('産地：北海道', '一口大に切って蒸し物や煮物に使えます。'),
    '白菜': ('産地：茨城県', '厚揚げやきのこと煮合わせる副菜向けです。'),
    'もやし': ('産地：栃木県', 'ツナと合わせた炒め物や汁物に使えます。'),
    '鶏もも肉': ('産地：宮崎県', '野菜と合わせた蒸し料理や照り焼きに使えます。'),
    '厚揚げ': ('製造地：神奈川県', '食べやすく切って白菜や舞茸と煮合わせます。'),
    '舞茸': ('産地：新潟県', '手でほぐして煮物や炊き込みご飯に加えられます。'),
    'ツナ缶': ('製造地：静岡県', '汁を切ってもやし炒めやサラダに使えます。'),
}

DEMO_BRANCH_LABELS = (
    ('青空マート（架空）', 'DEMO-SHIBUYA', '渋谷店（架空）', '東京都渋谷区・架空住所', 9, 22, '03-XXXX-0001'),
    ('青空マート（架空）', 'DEMO-SHINJUKU', '新宿店（架空）', '東京都新宿区・架空住所', 8, 23, '03-XXXX-0002'),
    ('みどり食品館（架空）', 'DEMO-YOKOHAMA', '横浜店（架空）', '神奈川県横浜市・架空住所', 10, 21, '045-XXX-0003'),
)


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

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Preview catalogue completion or replenishment.')
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument('--complete-catalogue', action='store_true', help='Complete missing fictional catalogue and branch labels; repair the verified legacy bread JAN.')
        modes.add_argument('--status', action='store_true', help='Read-only demo catalogue and inventory plan.')
        modes.add_argument('--replenish-only', action='store_true', help='Insert missing sellable demo lots only.')

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        if (settings.SETTINGS_MODULE != 'config.settings_greenfield'
                or db['ENGINE'] != 'django.db.backends.postgresql'
                or os.environ.get('FOOD_RESCUE_DB_TARGET') != 'integration_dev'
                or db['NAME'] != 'food_rescue_integration_dev'
                or db['HOST'] not in {'127.0.0.1', 'localhost'}
                or db['PORT'] != '5432'):
            raise CommandError('Seed requires the exact local integration PostgreSQL database.')
        dry_run = options.get('dry_run', False)
        if dry_run and not (options.get('complete_catalogue') or options.get('replenish_only')):
            raise CommandError('Use --dry-run with --complete-catalogue or --replenish-only.')
        if options.get('complete_catalogue'):
            self.complete_catalogue(write=not dry_run)
        elif options.get('status') or options.get('replenish_only'):
            self.refresh_demo_lots(write=bool(options.get('replenish_only')) and not dry_run)
        else:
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
            ('食パン', 'パン', ProductMaster.Storage.AMBIENT, '袋', Decimal('400.00'), '4901234567917'),
        ]:
            product = self.canonical_product(chain_id=chain.pk, name=name, expected_jan=jan,
                                             branches=(shibuya, shinjuku), position=len(products)+1, core=True)
            if product is None and ProductMaster.objects.filter(chain=chain, name=name).exists():
                raise CommandError('Unverified same-name demo product; review before initialization.')
            product, _ = ProductMaster.objects.get_or_create(
                pk=product.pk if product else None, chain=chain, name=name,
                defaults={'category': category, 'storage': storage, 'stock_unit': stock_unit, 'jan': jan,
                          'net_weight_grams': weight},
            )
            products.append(product)
        ProductImage.objects.get_or_create(
            product=products[0], storage_key='demo/products/tomato.jpg',
            defaults={'content_type': 'image/jpeg', 'alt_text': 'トマトの参考画像（架空）'}
        )
        today = timezone.localdate(timezone=ZoneInfo('Asia/Tokyo'))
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
        self.refresh_demo_lots(write=True)
        self.complete_labels(write=True)
        # Training examples are separate from purchase history and replenishment.
        for code, days, quantity in (('DEMO-EXAMPLE-EXPIRED', -1, 1), ('DEMO-EXAMPLE-EMPTY', 7, 0)):
            StoreLot.objects.get_or_create(
                branch=shibuya, lot_code=code,
                defaults={'product': products[0], 'quantity': quantity,
                          'regular_price': 250, 'sale_price': 180,
                          'expiry_date': today + timedelta(days=days),
                          'date_kind': StoreLot.DateKind.BEST_BEFORE},
            )
        self.stdout.write(self.style.SUCCESS('Seeded the fictional customer-to-cashier recipe-set flow.'))

    @staticmethod
    def demo_jan(group, index):
        # Restricted-circulation identifiers for the fictional catalogue.
        body = f'2098{group:02d}{index:06d}'
        check = -sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(body)) % 10
        return f'{body}{check}'

    @transaction.atomic
    def complete_catalogue(self, *, write=True):
        count = 0
        for group, (chain_name, rows) in enumerate((
            ('青空マート（架空）', DEMO_PRODUCTS), ('みどり食品館（架空）', SECOND_CHAIN_PRODUCTS),
        ), start=1):
            for index, (name, *_rest) in enumerate(rows, start=1):
                products = ProductMaster.objects.select_for_update() if write else ProductMaster.objects
                for product in products.filter(
                    chain__name=chain_name, name=name, jan__isnull=True,
                ):
                    # A matching name alone is insufficient to identify an old seeded master.
                    if not StoreLot.objects.filter(product=product, branch__chain_id=product.chain_id,
                                                   branch__store_code__in=('DEMO-SHIBUYA', 'DEMO-SHINJUKU', 'DEMO-YOKOHAMA'),
                                                   lot_code__startswith=f'DEMO33-{index:02d}-').exists():
                        continue
                    product.jan = self.demo_jan(group, index)
                    product.full_clean()
                    if write:
                        product.save(update_fields=['jan'])
                    count += 1
        corrected = 0
        breads = ProductMaster.objects.filter(chain__name='青空マート（架空）', name='食パン',
                                              jan='4901234567919')
        for product in (breads.select_for_update() if write else breads):
            branches = Branch.objects.filter(chain_id=product.chain_id,
                                             store_code__in=('DEMO-SHIBUYA', 'DEMO-SHINJUKU'))
            if not any(StoreLot.objects.filter(branch=branch, product=product,
                                               lot_code=f'DEMO-{branch.pk}-3').exists()
                       for branch in branches):
                continue
            if ProductMaster.objects.filter(chain_id=product.chain_id, jan='4901234567917').exists():
                self.stdout.write('Bread JAN collision; existing identifiers retained.')
                continue
            if write:
                product.jan = '4901234567917'
                product.full_clean()
                product.save(update_fields=['jan'])
            corrected += 1
        self.stdout.write(f'Demo JAN codes {"added" if write else "planned"}: {count}; '
                          f'bread checksum corrections: {corrected}')

        self.complete_labels(write=write)

    def complete_labels(self, *, write):
        product_count = branch_count = 0
        marked = '（デモ用架空データ）'
        evidence = {}
        for chain, code, name, address, start, end, phone in DEMO_BRANCH_LABELS:
            branches = Branch.objects.select_for_update() if write else Branch.objects
            branch = branches.filter(chain__name=chain, store_code=code, name=name).first()
            if branch is None:
                continue
            updates = {key: value for key, value in {
                'address': address, 'open_time': time(start), 'close_time': time(end), 'phone': phone,
            }.items() if getattr(branch, key) in (None, '')}
            if updates:
                if write:
                    branches.filter(pk=branch.pk).update(**updates)
                branch_count += 1
            evidence.setdefault(chain, []).append(branch)
        for group, (chain, rows) in enumerate((
            ('青空マート（架空）', ('トマト', '木綿豆腐', '食パン', *(row[0] for row in DEMO_PRODUCTS))),
            ('みどり食品館（架空）', tuple(row[0] for row in SECOND_CHAIN_PRODUCTS)),
        ), start=1):
            branches = evidence.get(chain, [])
            if not branches:
                continue
            for index, name in enumerate(rows):
                core = group == 1 and index < 3
                pos = index + 1 if core or group == 2 else index - 2
                jan = (('4901234567894', '4901234567900', '4901234567917')[index] if core else self.demo_jan(group, pos))
                p = self.canonical_product(chain_id=branches[0].chain_id, name=name, expected_jan=jan,
                                           branches=branches, position=pos, core=core)
                if p is None:
                    continue
                origin, description = DEMO_LABELS[name]
                updates = {}
                if not p.origin:
                    updates['origin'] = origin + marked
                if not p.description:
                    updates['description'] = description + marked
                if not p.spec and p.stock_unit and p.net_weight_grams:
                    grams = format(p.net_weight_grams.normalize(), 'f')
                    updates['spec'] = f'1{p.stock_unit}あたり {grams} g'
                if updates:
                    if write:
                        # Recheck each field so concurrent human edits are preserved.
                        for field, value in updates.items():
                            ProductMaster.objects.filter(pk=p.pk, **{field: getattr(p, field)}).update(**{field: value})
                    product_count += 1
        self.stdout.write(f'Demo labels {"completed" if write else "planned"}: products={product_count}, branches={branch_count}')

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
        for group, (product_chain, branches, product_rows, recipe_rows) in enumerate(groups, start=1):
            products = {}
            for index, (name, category, unit, weight, price) in enumerate(product_rows, start=1):
                product = self.canonical_product(chain_id=product_chain.pk, name=name,
                                                 expected_jan=self.demo_jan(group, index),
                                                 branches=branches, position=index, core=False)
                if product is None and ProductMaster.objects.filter(chain=product_chain, name=name).exists():
                    raise CommandError('Unverified same-name demo product; review before initialization.')
                product, _ = ProductMaster.objects.get_or_create(
                    pk=product.pk if product else None, chain=product_chain, name=name,
                    defaults={'category': category, 'stock_unit': unit, 'jan': self.demo_jan(group, index),
                              'net_weight_grams': Decimal(weight),
                              'storage': (ProductMaster.Storage.CHILLED
                                          if category in {'精肉', '鮮魚', '乳製品', '豆腐', '卵'}
                                          else ProductMaster.Storage.AMBIENT)},
                )
                products[name] = product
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

    def canonical_product(self, *, chain_id, name, expected_jan, branches, position, core):
        candidates = list(ProductMaster.objects.filter(chain_id=chain_id, name=name))
        proven = []
        for candidate in candidates:
            if candidate.jan == expected_jan:
                proven.append(candidate)
                continue
            for branch in branches:
                lots = StoreLot.objects.filter(branch=branch, product=candidate)
                legacy = (lots.filter(lot_code=f'DEMO-{branch.pk}-{position}') if core else
                          lots.filter(lot_code__startswith=f'DEMO33-{position:02d}-'))
                if legacy.exists():
                    proven.append(candidate)
                    break
        if len(proven) != 1:
            return None
        return proven[0]

    @transaction.atomic
    def refresh_demo_lots(self, *, write):
        today = timezone.localdate(timezone=ZoneInfo('Asia/Tokyo'))
        core = (('トマト', '野菜', '個', 200, 250), ('木綿豆腐', '豆腐', '丁', 300, 250),
                ('食パン', 'パン', '袋', 400, 250))
        groups = (
            ('青空マート（架空）', 'DEMO-SHIBUYA', (*core, *DEMO_PRODUCTS)),
            ('青空マート（架空）', 'DEMO-SHINJUKU', (*core, *DEMO_PRODUCTS)),
            ('みどり食品館（架空）', 'DEMO-YOKOHAMA', SECOND_CHAIN_PRODUCTS),
        )
        total = 0
        incomplete = False
        for chain_name, branch_code, rows in groups:
            branches = Branch.objects.filter(chain__name=chain_name, store_code=branch_code)
            branch = (branches.select_for_update() if write else branches).first()
            if not branch:
                incomplete = True
                self.stdout.write(f'{branch_code}: missing branch')
                continue
            catalogue = {}
            first_chain = branch_code != 'DEMO-YOKOHAMA'
            siblings = list(Branch.objects.filter(
                chain_id=branch.chain_id, store_code__in=(
                    ('DEMO-SHIBUYA', 'DEMO-SHINJUKU') if first_chain else ('DEMO-YOKOHAMA',))))

            current = set(visible_lots_for_branch(branch.pk).values_list('product_id', flat=True))
            missing = 0
            for index, (name, category, _, _, price) in enumerate(rows):
                base = first_chain and index < len(core)
                position = index + 1 if base or not first_chain else index - len(core) + 1
                jan = (('4901234567894', '4901234567900', '4901234567917')[index] if base else
                       self.demo_jan(1 if first_chain else 2, position))
                product = self.canonical_product(chain_id=branch.chain_id, name=name, expected_jan=jan,
                                                 branches=siblings, position=position, core=base)
                if product:
                    catalogue[name] = product
                if product is None or not product.active:
                    incomplete = True
                    continue
                if product.pk in current:
                    continue
                missing += 1
                if write:
                    self.create_replenishment_lot(
                        branch=branch, code=f'DEMO-R-{product.pk}-{today:%Y%m%d}',
                        defaults={'product': product, 'quantity': 8 + index if base else 12,
                                  'regular_price': price, 'sale_price': 180 if base else price - max(10, price // 5),
                                  'expiry_date': today + timedelta(days=(0, 1, 3, 5, 7)[index % 5]),
                                  'date_kind': StoreLot.DateKind.USE_BY if category in {'精肉', '鮮魚', '豆腐'} else StoreLot.DateKind.BEST_BEFORE,
                                  'waste_reduction_eligible': True, 'shelf_location': f'{category}売場',
                                  'featured_rank': index + 1 if index < 5 else None})
            total += missing
            self.stdout.write(f'{branch_code}: catalogue={len(catalogue)}/{len(rows)}, '
                              f'already available={len(current.intersection(p.pk for p in catalogue.values() if p.active))}, '
                              f'{"added" if write else "to replenish"}={missing}')
        if incomplete:
            self.stdout.write('Check missing or inactive demo catalogue entries; use seed_phase2 for initial setup.')
        if total and not write:
            self.stdout.write('Replenish demo inventory: .\\.venv\\Scripts\\python.exe manage.py seed_phase2 --replenish-only')
        return total
