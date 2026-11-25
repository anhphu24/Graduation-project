"""Idempotent fictional data for the isolated local PostgreSQL database only."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.models import ProductImage, ProductMaster, StoreLot
from coupons.models import CouponTemplate
from recipes.models import Recipe, RecipeIngredient, RecipeSet, RecipeSetItem
from stores.models import Branch, Chain, Membership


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
        customer, _ = user_model.objects.get_or_create(username='demo_customer_phase2')
        staff, _ = user_model.objects.get_or_create(username='demo_staff_phase2')
        for user in (customer, staff):
            user.set_unusable_password()
            user.save(update_fields=['password'])
        chain, _ = Chain.objects.get_or_create(name='青空マート（架空）')
        shibuya, _ = Branch.objects.get_or_create(chain=chain, name='渋谷店（架空）', defaults={'address': '東京都渋谷区・架空住所'})
        shinjuku, _ = Branch.objects.get_or_create(chain=chain, name='新宿店（架空）', defaults={'address': '東京都新宿区・架空住所'})
        Membership.objects.get_or_create(user=staff, chain=chain, branch=shibuya)
        products = []
        for name, category, storage in [
            ('トマト', '野菜', ProductMaster.Storage.AMBIENT),
            ('木綿豆腐', '豆腐', ProductMaster.Storage.CHILLED),
            ('食パン', 'パン', ProductMaster.Storage.AMBIENT),
        ]:
            product, _ = ProductMaster.objects.get_or_create(
                chain=chain, name=name, defaults={'category': category, 'storage': storage}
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
                              'date_kind': StoreLot.DateKind.BEST_BEFORE}
                )
                lots.append(lot)
        recipe, _ = Recipe.objects.get_or_create(
            title='トマトと豆腐のサラダ（架空）',
            defaults={'description': 'デモ用の簡単な献立', 'instructions': '食材を切って盛り付ける。',
                      'source': Recipe.Source.AI, 'generated_at': timezone.now()}
        )
        for product in products[:2]:
            RecipeIngredient.objects.get_or_create(recipe=recipe, product=product, defaults={'quantity_label': '1個'})
        recipe_set, _ = RecipeSet.objects.get_or_create(customer=customer, branch=shibuya, recipe=recipe)
        for lot in lots[:2]:
            RecipeSetItem.objects.get_or_create(recipe_set=recipe_set, lot=lot)
        CouponTemplate.objects.get_or_create(
            branch=shibuya, title='店頭限定 50円引き（架空）',
            defaults={'terms': '対象商品を店頭で購入する際に使用。予約・取り置きなし。',
                      'discount_kind': CouponTemplate.DiscountKind.YEN,
                      'discount_value': Decimal('50.00'),
                      'valid_from': timezone.now() - timedelta(days=1),
                      'valid_until': timezone.now() + timedelta(days=7)}
        )
        self.stdout.write(self.style.SUCCESS('Seeded 1 fictional chain, 2 branches, 3 products, 6 lots, 1 recipe, 1 set, 1 coupon template.'))
