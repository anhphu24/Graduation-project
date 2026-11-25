import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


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

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(discount_value__gt=0), name='coupons_template_positive_value')]

    def clean(self):
        super().clean()
        errors = {}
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

    def clean(self):
        super().clean()
        if self.coupon_id and self.branch_id and self.coupon.branch_id != self.branch_id:
            raise ValidationError({'branch': 'Redemption branch must match the issued coupon.'})
        if self.staff_id and self.branch_id and self.coupon_id:
            from stores.models import Membership

            if not self.staff.is_active or not Membership.objects.filter(
                user_id=self.staff_id, chain_id=self.coupon.branch.chain_id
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
