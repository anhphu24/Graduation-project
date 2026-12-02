"""Persist a customer's selected recipe ingredients without reserving stock."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.models import Profile
from catalog.models import StoreLot
from stores.models import Branch

from .api_services import public_recipes
from .models import RecipeIngredient, RecipeSet, RecipeSetItem


@transaction.atomic
def create_recipe_set(*, customer, branch_id, recipe_id, items):
    if not customer.is_active or not Profile.objects.filter(user=customer, role='customer').exists():
        raise PermissionDenied('An active customer account is required.')

    branch = get_object_or_404(Branch, pk=branch_id)
    recipe = get_object_or_404(public_recipes(), pk=recipe_id)
    requested = {item['lot_id']: item['quantity'] for item in items}
    if not requested or len(requested) != len(items):
        raise ValidationError({'items': ['Select distinct ingredient lots.']})

    lots = {
        lot.pk: lot for lot in StoreLot.objects.select_for_update().select_related('product').filter(
            pk__in=requested
        ).order_by('pk')
    }
    if len(lots) != len(requested):
        raise ValidationError({'items': ['An ingredient lot is unavailable.']})

    ingredient_product_ids = set(
        RecipeIngredient.objects.filter(recipe=recipe).values_list('product_id', flat=True)
    )
    required_product_ids = set(
        RecipeIngredient.objects.filter(recipe=recipe, required=True).values_list('product_id', flat=True)
    )
    selected_product_ids = {lot.product_id for lot in lots.values()}
    if not required_product_ids.issubset(selected_product_ids):
        raise ValidationError({'items': ['Select every required recipe ingredient.']})
    today = timezone.localdate()
    now_time = timezone.localtime().time().replace(tzinfo=None)
    for lot_id, quantity in requested.items():
        lot = lots[lot_id]
        if lot.branch_id != branch.pk or lot.product.chain_id != branch.chain_id:
            raise ValidationError({'items': ['All ingredient lots must belong to the selected branch.']})
        if lot.product_id not in ingredient_product_ids:
            raise ValidationError({'items': ['Selected products must be ingredients of the recipe.']})
        expired = lot.expiry_date < today or (
            lot.expiry_date == today and lot.expiry_time is not None and lot.expiry_time <= now_time
        )
        if not lot.active or not lot.product.active or expired or lot.quantity < quantity:
            raise ValidationError({'items': ['An ingredient lot is unavailable in the requested quantity.']})

    recipe_set = RecipeSet.objects.create(customer=customer, branch=branch, recipe=recipe)
    for lot_id, quantity in requested.items():
        lot = lots[lot_id]
        RecipeSetItem.objects.create(
            recipe_set=recipe_set, lot=lot, quantity=quantity,
            product_name_snapshot=lot.product.name, spec_snapshot=lot.product.spec,
            jan_snapshot=lot.product.jan, regular_price_snapshot=lot.regular_price,
            sale_price_snapshot=lot.sale_price, shelf_location_snapshot=lot.shelf_location,
        )
    return RecipeSet.objects.prefetch_related('items').get(pk=recipe_set.pk)
