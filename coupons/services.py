"""Transactional coupon operations. These functions are not HTTP endpoints."""

import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from stores.models import Membership

from .models import AuditLog, CouponRedemption, CouponTemplate, CustomerCoupon


@transaction.atomic
def issue_coupon(*, customer, template_id):
    if not customer.is_active:
        raise PermissionDenied('Inactive customer.')
    template = CouponTemplate.objects.select_related('branch__chain').get(pk=template_id)
    now = timezone.now()
    if not template.active or not (template.valid_from <= now < template.valid_until):
        raise ValidationError('Coupon offer is unavailable or expired.')
    coupon, created = CustomerCoupon.objects.get_or_create(
        template=template,
        customer=customer,
        defaults={
            'branch': template.branch,
            'chain_name': template.branch.chain.name,
            'branch_name': template.branch.name,
            'title': template.title,
            'terms': template.terms,
            'discount_kind': template.discount_kind,
            'discount_value': template.discount_value,
            'issued_at': now,
            'expires_at': template.valid_until,
        },
    )
    if created:
        AuditLog.objects.create(action=AuditLog.Action.ISSUE, actor=customer, branch=template.branch, coupon=coupon)
    return coupon


@transaction.atomic
def redeem_coupon(*, staff, token, branch_id, request_key):
    if not staff.is_active:
        raise PermissionDenied('Inactive staff member.')
    try:
        key = uuid.UUID(str(request_key))
        voucher_token = uuid.UUID(str(token))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValidationError('Invalid coupon token or request key.') from exc
    coupon = CustomerCoupon.objects.select_for_update().select_related('branch').get(token=voucher_token)
    if coupon.branch_id != branch_id:
        raise PermissionDenied('Coupon belongs to a different branch.')
    if not Membership.objects.filter(user=staff, chain_id=coupon.branch.chain_id, active=True).filter(
        Q(branch_id=branch_id) | Q(branch__isnull=True)
    ).exists():
        raise PermissionDenied('Staff membership does not cover this branch.')
    existing = CouponRedemption.objects.filter(coupon=coupon).first()
    if existing:
        if existing.request_key == key:
            return existing
        raise ValidationError('Coupon has already been redeemed.')
    if timezone.now() >= coupon.expires_at:
        raise ValidationError('Coupon has expired.')
    if CouponRedemption.objects.filter(request_key=key).exists():
        raise ValidationError('Request key has already been used.')
    redemption = CouponRedemption.objects.create(
        coupon=coupon, branch_id=branch_id, staff=staff, request_key=key, redeemed_at=timezone.now()
    )
    AuditLog.objects.create(action=AuditLog.Action.REDEEM, actor=staff, branch_id=branch_id, coupon=coupon,
                            details={'redemption_id': redemption.pk})
    return redemption
