"""Manager-controlled, lot-specific Tokyo time-sale schedules."""

from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from api.errors import Conflict
from catalog.models import StoreLot
from stores.models import Branch, TimeSaleWindow
from stores.permissions import can_manage_branch, has_branch_role


def _branch_for_manager(staff, branch_id):
    branch = get_object_or_404(Branch, pk=branch_id)
    if not can_manage_branch(staff, branch):
        raise NotFound()
    if not has_branch_role(staff, branch, {'manager'}):
        raise PermissionDenied('Manager permission is required.')
    return branch


def _validate_lot(branch, lot_id):
    if not StoreLot.objects.filter(pk=lot_id, branch=branch).exists():
        raise ValidationError({'lot_id': ['Lot must belong to this branch.']})


def _save(window):
    try:
        window.save()
    except ModelValidationError as error:
        raise ValidationError(error.message_dict if hasattr(error, 'message_dict') else error.messages) from error
    except IntegrityError:
        raise Conflict('Time-sale position conflicts with another schedule.') from None
    return window


@transaction.atomic
def create_time_sale(*, staff, branch_id, data):
    branch = _branch_for_manager(staff, branch_id)
    Branch.objects.select_for_update().get(pk=branch_id)
    _validate_lot(branch, data['lot_id'])
    return _save(TimeSaleWindow(branch=branch, **data))


@transaction.atomic
def update_time_sale(*, staff, branch_id, window_id, data):
    branch = _branch_for_manager(staff, branch_id)
    Branch.objects.select_for_update().get(pk=branch_id)
    window = get_object_or_404(TimeSaleWindow.objects.select_for_update(), pk=window_id, branch=branch)
    if 'lot_id' in data:
        _validate_lot(branch, data['lot_id'])
    for field, value in data.items():
        setattr(window, field, value)
    return _save(window)
