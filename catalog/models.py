from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F


class ProductMaster(models.Model):
    class Storage(models.TextChoices):
        AMBIENT = 'ambient', 'Ambient'
        CHILLED = 'chilled', 'Chilled'
        FROZEN = 'frozen', 'Frozen'

    chain = models.ForeignKey('stores.Chain', on_delete=models.PROTECT, related_name='product_masters')
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=80, blank=True)
    jan = models.CharField(max_length=13, null=True, blank=True)
    storage = models.CharField(max_length=12, choices=Storage.choices, default=Storage.AMBIENT)
    allergens = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    spec = models.CharField(max_length=180, null=True, blank=True)
    net_weight_grams = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    origin = models.CharField(max_length=180, null=True, blank=True)
    default_price_ex_tax = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tax_rate_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    stock_unit = models.CharField(max_length=20, null=True, blank=True)
    default_recipe_role = models.CharField(max_length=20, null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['chain', 'jan'], condition=Q(jan__isnull=False), name='catalog_unique_chain_jan'),
            models.CheckConstraint(condition=Q(net_weight_grams__gt=0), name='catalog_net_weight_positive'),
            models.CheckConstraint(condition=Q(default_price_ex_tax__gte=0), name='catalog_default_price_nonnegative'),
            models.CheckConstraint(condition=Q(tax_rate_percent__gte=0, tax_rate_percent__lte=100), name='catalog_tax_rate_range'),
        ]

    def clean(self):
        super().clean()
        if self._state.adding and not (self.stock_unit or '').strip():
            raise ValidationError({'stock_unit': 'New products require a stock unit.'})
        if self.jan == '':
            self.jan = None
        if self.jan is not None and (len(self.jan) not in (8, 13) or not self.jan.isascii() or not self.jan.isdecimal()):
            raise ValidationError({'jan': 'JAN must contain exactly 8 or 13 ASCII digits.'})

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class ProductImage(models.Model):
    product = models.ForeignKey(ProductMaster, on_delete=models.CASCADE, related_name='images')
    storage_key = models.CharField(max_length=500)
    content_type = models.CharField(max_length=80)
    alt_text = models.CharField(max_length=200, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['product', 'storage_key'], name='catalog_unique_image_key')]
        ordering = ['position', 'id']


class StoreLot(models.Model):
    class DateKind(models.TextChoices):
        BEST_BEFORE = 'best_before', 'Best before'
        USE_BY = 'use_by', 'Use by'

    branch = models.ForeignKey('stores.Branch', on_delete=models.PROTECT, related_name='store_lots')
    product = models.ForeignKey(ProductMaster, on_delete=models.PROTECT, related_name='store_lots')
    lot_code = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField(default=0)
    regular_price = models.DecimalField(max_digits=10, decimal_places=2)
    sale_price = models.DecimalField(max_digits=10, decimal_places=2)
    expiry_date = models.DateField()
    date_kind = models.CharField(max_length=12, choices=DateKind.choices)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    shelf_location = models.CharField(max_length=200, null=True, blank=True)
    waste_reduction_eligible = models.BooleanField(default=False)
    expiry_time = models.TimeField(null=True, blank=True)
    recommendation_enabled = models.BooleanField(default=True)
    featured_rank = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['branch', 'lot_code'], name='catalog_unique_branch_lot_code'),
            models.CheckConstraint(condition=Q(regular_price__gte=0), name='catalog_regular_price_nonnegative'),
            models.CheckConstraint(condition=Q(sale_price__gte=0) & Q(sale_price__lte=F('regular_price')), name='catalog_sale_price_valid'),
            models.CheckConstraint(condition=Q(featured_rank__gte=0), name='catalog_featured_rank_nonnegative'),
        ]
        indexes = [models.Index(fields=['branch', 'active', 'expiry_date'], name='catalog_branch_visible_idx')]

    def clean(self):
        super().clean()
        if self.branch_id and self.product_id and self.branch.chain_id != self.product.chain_id:
            raise ValidationError({'product': 'Product and branch must belong to the same chain.'})

    def __str__(self):
        return f'{self.branch_id}:{self.lot_code}'

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
