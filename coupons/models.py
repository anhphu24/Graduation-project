import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class CouponTemplate(models.Model):
    class DiscountKind(models.TextChoices):
        YEN = 'yen', 'Yen'
        PERCENT = 'percent', 'Percent'

    branch = models.ForeignKey('stores.Branch', on_delete=models.PROTECT, related_name='coupon_templates')
    title = models.CharField(max_length=180)
    terms = models.TextField()
    discount_kind = models.CharField(max_length=8, choices=DiscountKind.choices)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    code = models.CharField(max_length=40, null=True, blank=True)
    recipe = models.ForeignKey('recipes.Recipe', on_delete=models.PROTECT, related_name='coupon_templates', null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    daily_limit = models.IntegerField(null=True, blank=True)
    daily_start_time = models.TimeField(null=True, blank=True)
    daily_end_time = models.TimeField(null=True, blank=True)
    min_required_items = models.SmallIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(discount_value__gt=0), name='coupons_template_positive_value'),
            models.UniqueConstraint(fields=['branch', 'code'], name='coupons_unique_branch_code'),
            models.CheckConstraint(condition=Q(daily_limit__gt=0), name='coupons_daily_limit_positive'),
            models.CheckConstraint(condition=Q(min_required_items__gt=0), name='coupons_min_items_positive'),
            models.CheckConstraint(condition=Q(valid_until__gt=F('valid_from')), name='coupons_valid_period'),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self._state.adding and not (self.code or '').strip():
            errors['code'] = 'New coupon templates require a code.'
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            errors['valid_until'] = 'Expiry must be after start.'
        if self.discount_kind == self.DiscountKind.PERCENT and self.discount_value and self.discount_value > 100:
            errors['discount_value'] = 'Percentage cannot exceed 100.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class CustomerCoupon(models.Model):
    """Issued voucher. All terms are snapshots; redemption is recorded separately."""

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    template = models.ForeignKey(CouponTemplate, on_delete=models.PROTECT, related_name='issued_coupons')
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='customer_coupons')
    branch = models.ForeignKey('stores.Branch', on_delete=models.PROTECT, related_name='issued_coupons')
    chain_name = models.CharField(max_length=150)
    branch_name = models.CharField(max_length=150)
    title = models.CharField(max_length=180)
    terms = models.TextField()
    discount_kind = models.CharField(max_length=8, choices=CouponTemplate.DiscountKind.choices)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    recipe_set = models.ForeignKey('recipes.RecipeSet', on_delete=models.PROTECT, related_name='issued_coupons', null=True, blank=True)
    min_required_items_snapshot = models.SmallIntegerField(null=True, blank=True)
    eligibility_snapshot = models.JSONField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['template', 'customer'], name='coupons_one_per_customer_template'),
            models.CheckConstraint(condition=Q(discount_value__gt=0), name='coupons_issued_positive_value'),
            models.CheckConstraint(condition=Q(expires_at__gt=models.F('issued_at')), name='coupons_expiry_after_issue'),
        ]

    def clean(self):
        super().clean()
        if self.template_id and self.branch_id and self.template.branch_id != self.branch_id:
            raise ValidationError({'branch': 'Issued branch must match the template.'})
        if self.recipe_set_id and self.branch_id and self.recipe_set.branch_id != self.branch_id:
            raise ValidationError({'recipe_set': 'Recipe set must belong to the issued branch.'})
        if self.recipe_set_id and self.customer_id and self.recipe_set.customer_id != self.customer_id:
            raise ValidationError({'recipe_set': 'Recipe set must belong to the customer.'})

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('Issued coupons are immutable.')
        self.full_clean(validate_unique=False, validate_constraints=False)
        return super().save(*args, **kwargs)


class CouponRedemption(models.Model):
    coupon = models.OneToOneField(CustomerCoupon, on_delete=models.PROTECT, related_name='redemption')
    branch = models.ForeignKey('stores.Branch', on_delete=models.PROTECT, related_name='coupon_redemptions')
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='coupon_redemptions')
    request_key = models.UUIDField(unique=True)
    redeemed_at = models.DateTimeField()
    applied_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    co2_factor_snapshot = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(applied_discount_amount__gte=0), name='coupons_applied_discount_nonnegative'),
            models.CheckConstraint(condition=Q(co2_factor_snapshot__gt=0), name='coupons_co2_factor_positive'),
        ]

    def clean(self):
        super().clean()
        if self.coupon_id and self.branch_id and self.coupon.branch_id != self.branch_id:
            raise ValidationError({'branch': 'Redemption branch must match the issued coupon.'})
        if self.staff_id and self.branch_id and self.coupon_id:
            from stores.models import Membership

            if not self.staff.is_active or not Membership.objects.filter(
                user_id=self.staff_id, chain_id=self.coupon.branch.chain_id, active=True
            ).filter(Q(branch_id=self.branch_id) | Q(branch__isnull=True)).exists():
                raise ValidationError({'staff': 'Staff membership does not cover this branch.'})

    def save(self, *args, **kwargs):
        self.full_clean(validate_unique=False, validate_constraints=False)
        return super().save(*args, **kwargs)


class AuditLog(models.Model):
    class Action(models.TextChoices):
        ISSUE = 'coupon_issue', 'Coupon issued'
        REDEEM = 'coupon_redeem', 'Coupon redeemed'

    action = models.CharField(max_length=32, choices=Action.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='food_rescue_audit_entries')
    branch = models.ForeignKey('stores.Branch', on_delete=models.PROTECT, related_name='audit_entries')
    coupon = models.ForeignKey(CustomerCoupon, on_delete=models.PROTECT, related_name='audit_entries')
    created_at = models.DateTimeField(auto_now_add=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [models.Index(fields=['branch', 'created_at'], name='coupons_audit_branch_idx')]


class CouponTargetProduct(models.Model):
    template = models.ForeignKey(CouponTemplate, on_delete=models.CASCADE, related_name='target_products')
    product = models.ForeignKey('catalog.ProductMaster', on_delete=models.PROTECT, related_name='coupon_targets')
    required_quantity = models.SmallIntegerField()
    required = models.BooleanField()
    position = models.SmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['template', 'product'], name='coupons_unique_target_product'),
            models.CheckConstraint(condition=Q(required_quantity__gt=0), name='coupons_target_quantity_positive'),
        ]

    def clean(self):
        super().clean()
        if self.template_id and self.product_id and self.template.branch.chain_id != self.product.chain_id:
            raise ValidationError({'product': 'Product must belong to the coupon branch chain.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class RedemptionItem(models.Model):
    redemption = models.ForeignKey(CouponRedemption, on_delete=models.PROTECT, related_name='items')
    recipe_set_item = models.ForeignKey('recipes.RecipeSetItem', on_delete=models.PROTECT, related_name='redemption_items')
    verified_quantity = models.SmallIntegerField()
    confirmed_unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    confirmed_lot = models.ForeignKey('catalog.StoreLot', on_delete=models.PROTECT, null=True, blank=True, related_name='confirmed_redemption_items')
    base_sale_price_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    time_sale_discount_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_calculated_at = models.DateTimeField(null=True, blank=True)
    unit_weight_grams_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    waste_reduction_eligible_snapshot = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['redemption', 'recipe_set_item'], name='coupons_unique_redemption_item'),
            models.CheckConstraint(condition=Q(confirmed_unit_price__gte=0), name='coupons_confirmed_price_nonnegative'),
            models.CheckConstraint(condition=Q(unit_weight_grams_snapshot__gt=0), name='coupons_weight_snapshot_positive'),
            models.CheckConstraint(condition=Q(verified_quantity__gt=0), name='coupons_verified_quantity_positive'),
            models.CheckConstraint(
                condition=Q(waste_reduction_eligible_snapshot=False) | (
                    Q(unit_weight_grams_snapshot__isnull=False) & Q(unit_weight_grams_snapshot__gt=0)
                ),
                name='coupons_eligible_weight_required',
            ),
        ]

    def clean(self):
        super().clean()
        if self.waste_reduction_eligible_snapshot and self.unit_weight_grams_snapshot is None:
            raise ValidationError({'unit_weight_grams_snapshot': 'Eligible items require a confirmed weight.'})
        if self.redemption_id and self.recipe_set_item_id:
            if self.redemption.coupon.recipe_set_id != self.recipe_set_item.recipe_set_id:
                raise ValidationError({'recipe_set_item': 'Item must belong to the coupon recipe set.'})
            if self.redemption.branch_id != self.recipe_set_item.recipe_set.branch_id:
                raise ValidationError({'recipe_set_item': 'Item must belong to the redemption branch.'})
        if self.confirmed_lot_id and self.recipe_set_item_id:
            if (self.confirmed_lot.branch_id != self.recipe_set_item.recipe_set.branch_id
                    or self.confirmed_lot.product_id != self.recipe_set_item.lot.product_id):
                raise ValidationError({'confirmed_lot': 'Confirmed lot must be the same product at this branch.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
