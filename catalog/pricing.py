"""Authoritative tax-inclusive lot price at a server timestamp."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from zoneinfo import ZoneInfo

from django.utils import timezone

from stores.models import TimeSaleWindow


TOKYO = ZoneInfo('Asia/Tokyo')


@dataclass(frozen=True)
class EffectivePrice:
    unit_price: Decimal
    base_sale_price: Decimal
    time_sale_discount: Decimal
    time_sale_window_id: int | None
    calculated_at: object


def effective_lot_price(lot, *, at=None):
    at = at or timezone.now()
    local = at.astimezone(TOKYO)
    day = local.date()
    current_time = local.time().replace(tzinfo=None)
    window = TimeSaleWindow.objects.filter(
        branch_id=lot.branch_id, lot_id=lot.pk, active=True,
        effective_from__lte=day, effective_until__gte=day,
        start_time__lte=current_time, end_time__gt=current_time,
        discount_kind__isnull=False, discount_value__isnull=False,
    ).order_by('id').first()
    base = lot.sale_price
    if window is None:
        return EffectivePrice(base, base, Decimal('0'), None, at)
    if window.discount_kind == TimeSaleWindow.DiscountKind.FIXED:
        raw = window.discount_value
    else:
        raw = base * window.discount_value / Decimal('100')
    discount = min(base, raw.quantize(Decimal('1'), rounding=ROUND_DOWN))
    return EffectivePrice(base - discount, base, discount, window.pk, at)
