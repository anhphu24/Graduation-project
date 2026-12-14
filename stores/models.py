from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Chain(models.Model):
    name = models.CharField(max_length=150, unique=True)
    co2_factor_kg_per_kg = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.CheckConstraint(condition=Q(co2_factor_kg_per_kg__gt=0), name="stores_co2_factor_positive")
        ]

    def __str__(self):
        return self.name


class Branch(models.Model):
    chain = models.ForeignKey(
        Chain,
        on_delete=models.PROTECT,
        related_name="branches",
    )
    name = models.CharField(max_length=150)
    address = models.CharField(max_length=255)
    store_code = models.CharField(max_length=24, null=True, blank=True)
    partner_type = models.CharField(max_length=20, null=True, blank=True)
    phone = models.CharField(max_length=32, null=True, blank=True)
    open_time = models.TimeField(null=True, blank=True)
    close_time = models.TimeField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    floorplan_storage_key = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        ordering = ("chain__name", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("chain", "name"),
                name="stores_unique_branch_name_per_chain",
            ),
            models.UniqueConstraint(fields=("store_code",), name="stores_unique_store_code"),
            models.CheckConstraint(condition=Q(latitude__gte=-90, latitude__lte=90), name="stores_branch_latitude_range"),
            models.CheckConstraint(condition=Q(longitude__gte=-180, longitude__lte=180), name="stores_branch_longitude_range"),
        ]

    def __str__(self):
        return f"{self.chain.name} - {self.name}"

    def save(self, *args, **kwargs):
        if self._state.adding and (not (self.store_code or '').strip() or not (self.partner_type or '').strip()):
            raise ValidationError('New branches require store_code and partner_type.')
        return super().save(*args, **kwargs)


class Membership(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="store_memberships",
    )
    chain = models.ForeignKey(
        Chain,
        on_delete=models.PROTECT,
        related_name="memberships",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="memberships",
        blank=True,
        null=True,
        help_text="空欄の場合はチェーン全体を管理できます。",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    employee_code = models.CharField(max_length=40, null=True, blank=True)
    department = models.CharField(max_length=100, null=True, blank=True)
    permission_role = models.CharField(max_length=24, null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ("chain__name", "branch__name", "user__username")
        constraints = [
            models.UniqueConstraint(
                fields=("user", "chain"),
                condition=Q(branch__isnull=True),
                name="stores_unique_chain_manager",
            ),
            models.UniqueConstraint(
                fields=("user", "branch"),
                condition=Q(branch__isnull=False),
                name="stores_unique_branch_member",
            ),
            models.UniqueConstraint(
                fields=("branch", "employee_code"),
                condition=Q(branch__isnull=False, employee_code__isnull=False),
                name="stores_unique_branch_employee",
            ),
        ]

    def clean(self):
        super().clean()
        if self.branch_id and self.branch.chain_id != self.chain_id:
            raise ValidationError(
                {"branch": "店舗は選択したチェーンに所属している必要があります。"}
            )

    def save(self, *args, **kwargs):
        if self._state.adding and not (self.permission_role or '').strip():
            raise ValidationError({'permission_role': 'New memberships require a permission role.'})
        return super().save(*args, **kwargs)

    def __str__(self):
        scope = self.branch.name if self.branch_id else "チェーン全体"
        return f"{self.user} / {self.chain.name} / {scope}"


class StaffInvitation(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="staff_invitations")
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_staff_invitations")
    display_name = models.CharField(max_length=150)
    employee_code = models.CharField(max_length=40)
    department = models.CharField(max_length=100, null=True, blank=True)
    permission_role = models.CharField(max_length=24)
    activation_token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(expires_at__gt=F("created_at")), name="stores_invitation_expiry_valid")
        ]


class TimeSaleWindow(models.Model):
    class DiscountKind(models.TextChoices):
        FIXED = 'fixed', 'Fixed yen'
        PERCENT = 'percent', 'Percent'

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="time_sale_windows")
    lot = models.ForeignKey('catalog.StoreLot', on_delete=models.PROTECT, null=True, blank=True, related_name='time_sale_windows')
    label = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    position = models.SmallIntegerField()
    active = models.BooleanField()
    effective_from = models.DateField(null=True, blank=True)
    effective_until = models.DateField(null=True, blank=True)
    discount_kind = models.CharField(max_length=8, choices=DiscountKind.choices, null=True, blank=True)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("branch", "position"), name="stores_unique_time_sale_position"),
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="stores_time_sale_period"),
            models.CheckConstraint(condition=Q(effective_until__isnull=True) | Q(effective_from__isnull=True) | Q(effective_until__gte=F('effective_from')), name='stores_time_sale_dates'),
            models.CheckConstraint(condition=Q(discount_value__isnull=True) | Q(discount_value__gt=0), name='stores_time_sale_positive'),
        ]

    def clean(self):
        super().clean()
        errors = {}
        fields = (self.lot_id, self.effective_from, self.effective_until, self.discount_kind, self.discount_value)
        if any(value is not None and value != '' for value in fields) and not all(value is not None and value != '' for value in fields):
            errors['lot'] = 'A priced window requires a lot, dates and discount.'
        if self.lot_id and self.lot.branch_id != self.branch_id:
            errors['lot'] = 'Lot must belong to this branch.'
        if self.effective_from and self.effective_until and self.effective_until < self.effective_from:
            errors['effective_until'] = 'End date must not precede start date.'
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors['end_time'] = 'Overnight schedules are not supported.'
        if self.discount_value is not None and self.discount_value <= 0:
            errors['discount_value'] = 'Discount must be positive.'
        if self.discount_kind == self.DiscountKind.PERCENT and self.discount_value and self.discount_value > 100:
            errors['discount_value'] = 'Percentage cannot exceed 100.'
        if (self.lot_id and self.discount_kind == self.DiscountKind.FIXED
                and self.discount_value and self.discount_value > self.lot.sale_price):
            errors['discount_value'] = 'Fixed discount cannot exceed the current selling price.'
        if self.active and self.lot_id:
            today = timezone.localdate()
            if not self.lot.active or self.lot.expiry_date < today:
                errors['lot'] = 'Active time sales require an active, unexpired lot.'
            if self.effective_until and self.effective_until < today:
                errors['effective_until'] = 'Active time sales cannot end in the past.'
            if self.effective_until and self.effective_until > self.lot.expiry_date:
                errors['effective_until'] = 'Time sale cannot extend beyond lot expiry.'
            if (self.effective_until and self.effective_until == self.lot.expiry_date
                    and self.lot.expiry_time and self.end_time > self.lot.expiry_time):
                errors['end_time'] = 'Time sale cannot extend beyond lot expiry time.'
        if not errors and self.active and self.lot_id:
            overlap = type(self).objects.filter(
                branch_id=self.branch_id, lot_id=self.lot_id, active=True,
                effective_from__lte=self.effective_until, effective_until__gte=self.effective_from,
                start_time__lt=self.end_time, end_time__gt=self.start_time,
            ).exclude(pk=self.pk)
            if overlap.exists():
                errors['start_time'] = 'An active schedule overlaps this lot and period.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        from django.db import transaction
        with transaction.atomic():
            if self.branch_id:
                Branch.objects.select_for_update().get(pk=self.branch_id)
            # Retain the original database-error behavior for legacy display-only
            # rows; new priced schedules receive full validation on every write.
            if self.lot_id:
                self.full_clean()
            return super().save(*args, **kwargs)
