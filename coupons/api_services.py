"""Validated voucher operations used only by the recipe-set HTTP API.

The older issue_coupon/redeem_coupon functions remain available for historical
callers, but cannot produce the purchase evidence required by this API.
"""

from collections import Counter
from decimal import Decimal, ROUND_DOWN

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from api.errors import Conflict
from catalog.models import StoreLot, StockMovement
from catalog.pricing import effective_lot_price
from accounts.models import Profile
from recipes.models import RecipeSet
from recipes.api_services import public_recipes
from recipes.services import create_recipe_set
from stores.models import Branch
from stores.permissions import can_manage_branch

from .models import (
    AuditLog, CouponRedemption, CouponTargetProduct, CouponTemplate,
    CustomerCoupon, RedemptionItem,
)


def _required_targets(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get('version') != 1:
        raise Conflict('Coupon eligibility evidence is incomplete.')
    targets = snapshot.get('targets')
    if not isinstance(targets, list) or not targets:
        raise Conflict('Coupon eligibility evidence is incomplete.')
    if not all(
        isinstance(target, dict)
        and type(target.get('product_id')) is int and target['product_id'] > 0
        and type(target.get('required_quantity')) is int and target['required_quantity'] > 0
        and isinstance(target.get('required'), bool)
        for target in targets
    ):
        raise Conflict('Coupon eligibility evidence is incomplete.')
    return targets


def _selected_items(snapshot):
    selected = snapshot.get('selected_items') if isinstance(snapshot, dict) else None
    if not isinstance(selected, list) or not selected:
        raise Conflict('Coupon ingredient-set evidence is incomplete.')
    fields = ('recipe_set_item_id', 'lot_id', 'product_id', 'quantity')
    if not all(
        isinstance(entry, dict)
        and all(type(entry.get(field)) is int and entry[field] > 0 for field in fields)
        for entry in selected
    ):
        raise Conflict('Coupon ingredient-set evidence is incomplete.')
    by_id = {entry['recipe_set_item_id']: entry for entry in selected}
    if len(by_id) != len(selected):
        raise Conflict('Coupon ingredient-set evidence is incomplete.')
    return by_id


def _validate_configured_eligibility(*, selected_items, targets, min_required_items):
    """Apply only requirements explicitly configured on the offer."""
    selected = Counter()
    for item in selected_items:
        selected[item.lot.product_id] += item.quantity
    for target in targets:
        if target['required'] and selected[target['product_id']] < target['required_quantity']:
            raise ValidationError({'items': ['Required coupon products or quantities are missing.']})
    if min_required_items is not None and sum(selected.values()) < min_required_items:
        raise ValidationError({'items': ['The configured minimum item quantity is not met.']})


def _same_issued_coupon(existing, recipe_set_id):
    snapshot = existing.eligibility_snapshot
    if existing.recipe_set_id != recipe_set_id:
        return False
    try:
        _required_targets(snapshot)
        _selected_items(snapshot)
    except Conflict:
        return False
    return True


def _same_acquisition(existing, *, branch_id, recipe_id, items):
    """Match a retry to persisted, complete purchase evidence, independent of item order."""
    recipe_set = existing.recipe_set
    if not recipe_set or recipe_set.branch_id != branch_id or recipe_set.recipe_id != recipe_id:
        return False
    try:
        _required_targets(existing.eligibility_snapshot)
        _selected_items(existing.eligibility_snapshot)
    except Conflict:
        return False
    requested = sorted((item['lot_id'], item['quantity']) for item in items)
    recorded = sorted((item.lot_id, item.quantity) for item in recipe_set.items.all())
    return requested == recorded


@transaction.atomic
def acquire_recipe_set_coupon(*, customer, template_id, branch_id, recipe_id, items):
    """Create the recipe set and coupon as one operation; return exact retries safely."""
    if not customer.is_active or not Profile.objects.filter(user=customer, role='customer').exists():
        raise PermissionDenied('An active customer account is required.')

    # Serialize all acquisitions by this customer before checking the unique offer.
    # Unlike locking an absent coupon row, the customer row exists on every request.
    locked_customer = get_user_model().objects.select_for_update().get(pk=customer.pk)
    if not locked_customer.is_active or not Profile.objects.filter(user=locked_customer, role='customer').exists():
        raise PermissionDenied('An active customer account is required.')
    existing = CustomerCoupon.objects.select_related('recipe_set').filter(
        customer=customer, template_id=template_id,
    ).first()
    if existing:
        if _same_acquisition(existing, branch_id=branch_id, recipe_id=recipe_id, items=items):
            return existing, existing.recipe_set, False
        raise Conflict('A coupon for this offer has already been issued with different ingredients.')

    recipe_set = create_recipe_set(
        customer=customer, branch_id=branch_id, recipe_id=recipe_id, items=items,
    )
    coupon, created = issue_recipe_set_coupon(
        customer=customer, template_id=template_id, recipe_set_id=recipe_set.pk,
    )
    return coupon, recipe_set, created


@transaction.atomic
def issue_recipe_set_coupon(*, customer, template_id, recipe_set_id):
    if not customer.is_active or not Profile.objects.filter(user=customer, role='customer').exists():
        raise PermissionDenied('An active customer account is required.')
    recipe_set = get_object_or_404(
        RecipeSet.objects.select_related('branch', 'recipe').prefetch_related(
            'items__lot__product'), pk=recipe_set_id, customer=customer,
    )
    template = get_object_or_404(
        CouponTemplate.objects.select_for_update().select_related('branch__chain'),
        pk=template_id,
    )
    existing = CustomerCoupon.objects.filter(template=template, customer=customer).first()
    if existing:
        if _same_issued_coupon(existing, recipe_set.pk):
            return existing, False
        raise Conflict('A coupon for this offer has already been issued to this customer.')
    if template.branch_id != recipe_set.branch_id:
        raise Conflict('The offer and recipe set belong to different branches.')
    if template.recipe_id is not None and template.recipe_id != recipe_set.recipe_id:
        raise ValidationError({'recipe_set_id': ['The recipe does not match this offer.']})
    if not public_recipes().filter(pk=recipe_set.recipe_id).exists():
        raise Conflict('This recipe is not approved for customer use.')
    now = timezone.now()
    if not template.active or not template.valid_from <= now < template.valid_until:
        raise Conflict('This offer is not currently available.')

    targets = list(CouponTargetProduct.objects.filter(template=template).order_by('position', 'id'))
    if not targets:
        raise Conflict('This offer has no configured product eligibility requirements.')
    target_snapshot = [
        {'product_id': target.product_id, 'required_quantity': target.required_quantity,
         'required': target.required} for target in targets
    ]
    items = list(recipe_set.items.all())
    if not items:
        raise ValidationError({'recipe_set_id': ['Recipe set has no selected products.']})
    recipe_product_ids = set(recipe_set.recipe.ingredients.values_list('product_id', flat=True))
    for item in items:
        if item.lot.branch_id != recipe_set.branch_id or item.lot.product_id not in recipe_product_ids:
            raise ValidationError({'recipe_set_id': ['A selected lot does not match the recipe or branch.']})
    _validate_configured_eligibility(
        selected_items=items, targets=target_snapshot, min_required_items=template.min_required_items,
    )
    if not any(item.lot.product_id in {target['product_id'] for target in target_snapshot} for item in items):
        raise ValidationError({'items': ['No selected product is eligible for this offer.']})

    try:
        with transaction.atomic():
            coupon = CustomerCoupon.objects.create(
                template=template, customer=customer, branch=template.branch,
                chain_name=template.branch.chain.name, branch_name=template.branch.name,
                title=template.title, terms=template.terms, discount_kind=template.discount_kind,
                discount_value=template.discount_value, issued_at=now, expires_at=template.valid_until,
                recipe_set=recipe_set, min_required_items_snapshot=template.min_required_items,
                eligibility_snapshot={
                    'version': 1, 'targets': target_snapshot,
                    'selected_items': [
                        {'recipe_set_item_id': item.pk, 'lot_id': item.lot_id,
                         'product_id': item.lot.product_id, 'quantity': item.quantity}
                        for item in items
                    ],
                },
            )
    except IntegrityError:
        existing = CustomerCoupon.objects.filter(template=template, customer=customer).first()
        if existing and _same_issued_coupon(existing, recipe_set.pk):
            return existing, False
        raise Conflict('A coupon for this offer has already been issued to this customer.') from None
    AuditLog.objects.create(action=AuditLog.Action.ISSUE, actor=customer, branch=template.branch, coupon=coupon)
    return coupon, True


def verify_coupon(*, staff, token, branch_id):
    branch = get_object_or_404(Branch, pk=branch_id)
    if not can_manage_branch(staff, branch):
        raise NotFound()
    coupon = get_object_or_404(
        CustomerCoupon.objects.select_related('recipe_set'), token=token, branch_id=branch_id,
    )
    if coupon.recipe_set_id is None:
        raise Conflict('This legacy coupon has no confirmed recipe set.')
    _required_targets(coupon.eligibility_snapshot)
    _selected_items(coupon.eligibility_snapshot)
    if CouponRedemption.objects.filter(coupon=coupon).exists():
        raise Conflict('Coupon has already been redeemed.')
    if timezone.now() >= coupon.expires_at:
        raise Conflict('Coupon has expired.')
    return coupon


def _same_redemption(existing, payload):
    if (existing.applied_discount_amount != payload['applied_discount_amount']
            or existing.verified_at != payload['verified_at']):
        return False
    if existing.coupon.recipe_set_id is None:
        return False
    selected = {item.pk: item.lot_id for item in existing.coupon.recipe_set.items.all()}
    if any(line['recipe_set_item_id'] not in selected for line in payload['items']):
        return False
    expected = sorted(
        (line['recipe_set_item_id'], line.get('confirmed_lot_id') or selected[line['recipe_set_item_id']],
         line['verified_quantity'], line['confirmed_unit_price']) for line in payload['items']
    )
    actual = sorted(
        (line.recipe_set_item_id, line.confirmed_lot_id or selected[line.recipe_set_item_id],
         line.verified_quantity, line.confirmed_unit_price)
        for line in existing.items.all()
    )
    return expected == actual


def _calculated_discount(*, coupon, eligible_subtotal):
    if coupon.discount_kind == CouponTemplate.DiscountKind.YEN:
        raw = coupon.discount_value
    elif coupon.discount_kind == CouponTemplate.DiscountKind.PERCENT:
        raw = eligible_subtotal * coupon.discount_value / Decimal('100')
    else:
        raise Conflict('Coupon discount conditions are invalid.')
    return min(raw, eligible_subtotal).quantize(Decimal('1'), rounding=ROUND_DOWN)


@transaction.atomic
def redeem_verified_coupon(*, staff, token, branch_id, payload):
    branch = get_object_or_404(Branch, pk=branch_id)
    if not can_manage_branch(staff, branch):
        raise NotFound()
    coupon = get_object_or_404(
        CustomerCoupon.objects.select_for_update().select_related('branch__chain'),
        token=token, branch_id=branch_id,
    )
    existing = CouponRedemption.objects.filter(coupon=coupon).prefetch_related('items').first()
    if existing:
        if existing.request_key == payload['request_key'] and _same_redemption(existing, payload):
            return existing, False
        raise Conflict('Coupon has already been redeemed or retry data differs.')
    if CouponRedemption.objects.filter(request_key=payload['request_key']).exists():
        raise Conflict('Request key belongs to another redemption.')
    if coupon.recipe_set_id is None:
        raise Conflict('This legacy coupon has no confirmed recipe set.')
    targets = _required_targets(coupon.eligibility_snapshot)
    selected_by_id = _selected_items(coupon.eligibility_snapshot)
    # Schedule edits and manual adjustments take this branch lock first. Holding
    # it through price evaluation and commit prevents a schedule changing
    # midway through a confirmed checkout.
    Branch.objects.select_for_update().get(pk=branch_id)

    set_items = {
        item.pk: item for item in coupon.recipe_set.items.select_related('lot__product').all()
    }
    submitted = payload['items']
    if len({line['recipe_set_item_id'] for line in submitted}) != len(submitted):
        raise ValidationError({'items': ['A purchased item cannot appear twice.']})
    confirmed = Counter()
    quantities_by_lot = Counter()
    eligible_subtotal = Decimal('0')
    eligible_product_ids = {target['product_id'] for target in targets}
    lot_ids = sorted({line.get('confirmed_lot_id') or set_items[line['recipe_set_item_id']].lot_id
                      for line in submitted if line['recipe_set_item_id'] in set_items})
    locked_lots = {lot.pk: lot for lot in StoreLot.objects.select_for_update().select_related('product')
                   .filter(pk__in=lot_ids).order_by('pk')}
    # Price, expiry and coupon validity share the confirmation instant after
    # waiting on all transaction locks (including a possible time boundary).
    now = timezone.now()
    if now >= coupon.expires_at:
        raise Conflict('Coupon has expired.')
    if payload['verified_at'] > now:
        raise ValidationError({'verified_at': ['Confirmation time cannot be in the future.']})
    if payload['verified_at'] < coupon.issued_at:
        raise ValidationError({'verified_at': ['Confirmation time cannot precede coupon issuance.']})
    priced = {}
    for line in submitted:
        item = set_items.get(line['recipe_set_item_id'])
        if item is None or item.lot.branch_id != branch_id:
            raise ValidationError({'items': ['Purchased item does not belong to this coupon and branch.']})
        selected = selected_by_id.get(item.pk)
        if (selected is None or selected.get('lot_id') != item.lot_id
                or selected.get('product_id') != item.lot.product_id):
            raise Conflict('The selected product changed after coupon issuance.')
        if line['verified_quantity'] > selected.get('quantity', 0):
            raise ValidationError({'items': ['Purchased quantity exceeds the selected recipe-set quantity.']})
        confirmed_lot_id = line.get('confirmed_lot_id') or item.lot_id
        lot = locked_lots.get(confirmed_lot_id)
        if lot is None or lot.branch_id != branch_id or lot.product_id != item.lot.product_id:
            raise ValidationError({'items': ['Confirmed lot must be the same product at this branch.']})
        if not lot.active or not lot.product.active or lot.expiry_date < timezone.localdate(now) or (
            lot.expiry_date == timezone.localdate(now) and lot.expiry_time is not None
            and lot.expiry_time <= timezone.localtime(now).time().replace(tzinfo=None)
        ):
            raise Conflict('Confirmed lot is inactive or expired.')
        price = effective_lot_price(lot, at=now)
        if line['confirmed_unit_price'] != price.unit_price:
            raise ValidationError({'items': ['Confirmed unit price differs from the current server price.']})
        quantities_by_lot[lot.pk] += line['verified_quantity']
        priced[item.pk] = (lot, price)
        confirmed[item.lot.product_id] += line['verified_quantity']
        if item.lot.product_id in eligible_product_ids:
            eligible_subtotal += line['verified_quantity'] * price.unit_price
        if lot.waste_reduction_eligible and lot.product.net_weight_grams is None:
            raise Conflict('Weight is missing for a waste-reduction eligible product.')
    for lot_id, quantity in quantities_by_lot.items():
        if locked_lots[lot_id].quantity < quantity:
            raise Conflict('Confirmed lot has insufficient stock.')
    for target in targets:
        if target['required'] and confirmed[target['product_id']] < target['required_quantity']:
            raise ValidationError({'items': ['Required purchased products or quantities are missing.']})
    if (coupon.min_required_items_snapshot is not None
            and sum(confirmed.values()) < coupon.min_required_items_snapshot):
        raise ValidationError({'items': ['The configured minimum purchase quantity is not met.']})
    if eligible_subtotal <= 0:
        raise ValidationError({'items': ['No eligible purchase amount was confirmed.']})
    expected_discount = _calculated_discount(coupon=coupon, eligible_subtotal=eligible_subtotal)
    if payload['applied_discount_amount'] != expected_discount:
        raise ValidationError({'applied_discount_amount': ['Actual discount does not match the coupon conditions.']})

    try:
        with transaction.atomic():
            redemption = CouponRedemption.objects.create(
                coupon=coupon, branch_id=branch_id, staff=staff,
                request_key=payload['request_key'], redeemed_at=now,
                verified_at=payload['verified_at'],
                applied_discount_amount=payload['applied_discount_amount'],
                co2_factor_snapshot=coupon.branch.chain.co2_factor_kg_per_kg,
            )
    except IntegrityError:
        raise Conflict('Coupon or request key has already been redeemed.') from None
    for line in submitted:
        item = set_items[line['recipe_set_item_id']]
        lot, price = priced[item.pk]
        redemption_item = RedemptionItem.objects.create(
            redemption=redemption, recipe_set_item=item,
            verified_quantity=line['verified_quantity'],
            confirmed_unit_price=line['confirmed_unit_price'],
            confirmed_lot=lot, base_sale_price_snapshot=price.base_sale_price,
            time_sale_discount_snapshot=price.time_sale_discount,
            price_calculated_at=now,
            unit_weight_grams_snapshot=lot.product.net_weight_grams,
            waste_reduction_eligible_snapshot=lot.waste_reduction_eligible,
        )
        # A purchased line has one movement, even when several lines share a lot.
        before = lot.quantity
        lot.quantity -= line['verified_quantity']
        lot.save(update_fields=['quantity'])
        StockMovement.objects.create(
            lot=lot, branch_id=branch_id, quantity_delta=-line['verified_quantity'],
            quantity_before=before, quantity_after=lot.quantity,
            kind=StockMovement.Kind.REDEMPTION, actor=staff,
            reason='Confirmed coupon purchase', redemption_item=redemption_item,
        )
    AuditLog.objects.create(
        action=AuditLog.Action.REDEEM, actor=staff, branch_id=branch_id, coupon=coupon,
        details={'redemption_id': redemption.pk},
    )
    return redemption, True
