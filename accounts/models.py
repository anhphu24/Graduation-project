from django.db import models
from django.conf import settings


class Profile(models.Model):

    # アカウント種別
    ROLE_CHOICES = [
        ('customer', '一般利用者'),
        ('shop', '店舗利用者'),
    ]

    # 性別
    GENDER_CHOICES = [
        ('male', '男性'),
        ('female', '女性'),
        ('other', 'その他'),
    ]

    # ユーザーとの関連付け
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile'
    )

    # フリガナ
    family_kana = models.CharField(
        max_length=100,
        blank=True
    )

    given_kana = models.CharField(
        max_length=100,
        blank=True
    )

    # 性別
    gender = models.CharField(
        max_length=10,
        choices=GENDER_CHOICES,
        blank=True
    )

    # アカウント種別
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='customer'
    )

    shopping_postal_code = models.CharField(max_length=8, null=True, blank=True)
    shopping_prefecture = models.CharField(max_length=40, null=True, blank=True)
    shopping_city = models.CharField(max_length=100, null=True, blank=True)
    shopping_street = models.CharField(max_length=255, null=True, blank=True)
    prioritize_nearby = models.BooleanField(default=False)

    def __str__(self):
        return self.user.username


class PasswordResetThrottle(models.Model):
    """Fixed-window counters keyed by an HMAC of an IP address or email."""

    key_hash = models.CharField(max_length=64, unique=True)
    window_started_at = models.DateTimeField()
    attempt_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    def __str__(self):
        return f'{self.key_hash[:12]}… / {self.attempt_count}'


class SocialIdentity(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='social_identities'
    )
    provider = models.CharField(max_length=40)
    provider_subject = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['provider', 'provider_subject'], name='accounts_unique_social_subject'
            )
        ]
