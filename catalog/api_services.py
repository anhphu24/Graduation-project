"""Branch-scoped inventory writes for authenticated store staff."""

from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from api.errors import Conflict
from stores.models import Branch
from stores.permissions import can_manage_branch, has_branch_role

from .models import ProductMaster, StoreLot, StockMovement


def _authorized_branch(*, staff, branch_id):
    branch = get_object_or_404(Branch.objects.select_related('chain'), pk=branch_id)
    if not can_manage_branch(staff, branch):
        raise NotFound()
    return branch


def _validate_active_lot(lot):
    if not lot.active:
        return
    today = timezone.localdate()
    if lot.expiry_date < today:
        raise ValidationError({'expiry_date': ['An active lot cannot already be expired.']})
    if lot.expiry_date == today and lot.expiry_time is not None:
        if lot.expiry_time <= timezone.localtime().time().replace(tzinfo=None):
            raise ValidationError({'expiry_time': ['An active lot cannot already be expired.']})


def _model_validation(error):
    if hasattr(error, 'message_dict'):
        return ValidationError(error.message_dict)
    return ValidationError({'non_field_errors': error.messages})


def visible_lots_for_branch(branch_id):
    """Return a current stock snapshot for public discovery and recipe previews."""
    today = timezone.localdate()
    now_time = timezone.localtime().time().replace(tzinfo=None)
    current = Q(expiry_date__gt=today) | Q(expiry_date=today, expiry_time__isnull=True) | Q(
        expiry_date=today, expiry_time__gt=now_time,
    )
    return StoreLot.objects.filter(
        current, branch_id=branch_id, active=True, product__active=True, quantity__gt=0,
    ).select_related('product').prefetch_related('product__images')


@transaction.atomic
def create_product_master(*, staff, branch_id, data):
    branch = _authorized_branch(staff=staff, branch_id=branch_id)
    if not has_branch_role(staff, branch, {'manager', 'editor'}, require_chain_scope=True):
        raise PermissionDenied('Chain-level product management permission is required.')
    if ProductMaster.objects.filter(chain=branch.chain, jan=data['jan']).exists():
        raise Conflict('JAN already exists in this chain.')
    product = ProductMaster(chain=branch.chain, **data)
    try:
        with transaction.atomic():
            product.save()
    except ModelValidationError as error:
        raise _model_validation(error) from error
    except IntegrityError:
        raise Conflict('JAN already exists in this chain.') from None
    return product


@transaction.atomic
def create_store_lot(*, staff, branch_id, data):
    branch = _authorized_branch(staff=staff, branch_id=branch_id)
    if not has_branch_role(staff, branch, {'manager', 'editor'}):
        raise PermissionDenied('Inventory management permission is required.')
    product = get_object_or_404(ProductMaster, pk=data['product_id'], chain=branch.chain)
    if not product.active:
        raise Conflict('Inactive products cannot be assigned to a new lot.')
    if StoreLot.objects.filter(branch=branch, lot_code=data['lot_code']).exists():
        raise Conflict('Lot code already exists at this branch.')
    values = dict(data)
    values.pop('product_id')
    lot = StoreLot(branch=branch, product=product, **values)
    if lot.sale_price > lot.regular_price:
        raise ValidationError({'sale_price': ['Sale price cannot exceed regular price.']})
    _validate_active_lot(lot)
    try:
        with transaction.atomic():
            lot.save()
    except ModelValidationError as error:
        raise _model_validation(error) from error
    except IntegrityError:
        raise Conflict('Lot code already exists at this branch.') from None
    return lot


@transaction.atomic
def update_store_lot(*, staff, branch_id, lot_id, data):
    branch = _authorized_branch(staff=staff, branch_id=branch_id)
    if not has_branch_role(staff, branch, {'manager', 'editor'}):
        raise PermissionDenied('Inventory management permission is required.')
    lot = get_object_or_404(StoreLot.objects.select_for_update().select_related('product'), pk=lot_id, branch=branch)
    previous_quantity = lot.quantity
    for field, value in data.items():
        setattr(lot, field, value)
    if lot.sale_price > lot.regular_price:
        raise ValidationError({'sale_price': ['Sale price cannot exceed regular price.']})
    _validate_active_lot(lot)
    try:
        lot.save()
    except ModelValidationError as error:
        raise _model_validation(error) from error
    if lot.quantity != previous_quantity:
        StockMovement.objects.create(
            lot=lot, branch=branch, quantity_delta=lot.quantity - previous_quantity,
            quantity_before=previous_quantity, quantity_after=lot.quantity,
            kind=StockMovement.Kind.LEGACY_PATCH, actor=staff,
            reason='Existing inventory quantity PATCH',
        )
    return lot


@transaction.atomic
def adjust_store_lot(*, staff, branch_id, lot_id, request_key, quantity_delta, reason):
    branch = _authorized_branch(staff=staff, branch_id=branch_id)
    if not has_branch_role(staff, branch, {'manager', 'editor'}):
        raise PermissionDenied('Inventory adjustment permission is required.')
    if not reason.strip() or quantity_delta == 0:
        raise ValidationError({'quantity_delta': ['A nonzero change and reason are required.']})
    # Locking the branch serializes request-key checks even when the movement is absent.
    Branch.objects.select_for_update().get(pk=branch.pk)
    existing = StockMovement.objects.filter(request_key=request_key).first()
    if existing:
        if (existing.kind == StockMovement.Kind.ADJUSTMENT and existing.branch_id == branch_id
                and existing.lot_id == lot_id and existing.actor_id == staff.pk
                and existing.quantity_delta == quantity_delta
                and existing.reason == reason):
            return existing, False
        raise Conflict('Adjustment request key belongs to different data.')
    lot = get_object_or_404(StoreLot.objects.select_for_update(), pk=lot_id, branch=branch)
    before = lot.quantity
    after = before + quantity_delta
    if after < 0:
        raise Conflict('Insufficient stock for this adjustment.')
    lot.quantity = after
    lot.save(update_fields=['quantity'])
    movement = StockMovement.objects.create(
        lot=lot, branch=branch, quantity_delta=quantity_delta, quantity_before=before,
        quantity_after=after, kind=StockMovement.Kind.ADJUSTMENT, actor=staff,
        reason=reason, request_key=request_key,
    )
    return movement, True
