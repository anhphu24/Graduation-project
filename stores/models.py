from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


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
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="time_sale_windows")
    label = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    position = models.SmallIntegerField()
    active = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("branch", "position"), name="stores_unique_time_sale_position"),
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="stores_time_sale_period"),
        ]
