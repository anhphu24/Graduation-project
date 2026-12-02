"""Branch-scoped indicators from complete, cashier-confirmed coupon redemptions."""

from decimal import Decimal

from coupons.models import CouponRedemption


def branch_dashboard(branch):
    rescued_grams = Decimal('0')
    co2_kg = Decimal('0')
    revenue = Decimal('0')
    redemption_count = 0
    co2_unavailable = False

    redemptions = CouponRedemption.objects.filter(
        branch=branch, verified_at__isnull=False,
        applied_discount_amount__isnull=False,
        coupon__recipe_set__isnull=False,
    ).select_related('coupon').prefetch_related('items__recipe_set_item__lot')
    for redemption in redemptions:
        snapshot = redemption.coupon.eligibility_snapshot
        if not isinstance(snapshot, dict) or snapshot.get('version') != 1:
            continue
        targets = snapshot.get('targets')
        selected = snapshot.get('selected_items')
        if not isinstance(targets, list) or not targets or not isinstance(selected, list) or not selected:
            continue
        try:
            eligible_product_ids = {target['product_id'] for target in targets}
            selected_products = {entry['recipe_set_item_id']: entry['product_id'] for entry in selected}
        except (KeyError, TypeError):
            continue
        items = list(redemption.items.all())
        if not items or any(
            item.verified_quantity <= 0 or item.confirmed_unit_price < 0
            or item.recipe_set_item_id not in selected_products
            or (item.waste_reduction_eligible_snapshot and
                (item.unit_weight_grams_snapshot is None or item.unit_weight_grams_snapshot <= 0))
            for item in items
        ):
            continue
        eligible_total = sum((
            item.verified_quantity * item.confirmed_unit_price
            for item in items
            if selected_products[item.recipe_set_item_id] in eligible_product_ids
        ), Decimal('0'))
        if eligible_total <= 0 or redemption.applied_discount_amount < 0 or redemption.applied_discount_amount > eligible_total:
            continue

        redemption_count += 1
        revenue += eligible_total - redemption.applied_discount_amount
        for item in items:
            if (selected_products[item.recipe_set_item_id] in eligible_product_ids
                    and item.waste_reduction_eligible_snapshot):
                item_kg = item.verified_quantity * item.unit_weight_grams_snapshot / Decimal('1000')
                rescued_grams += item.verified_quantity * item.unit_weight_grams_snapshot
                if redemption.co2_factor_snapshot is None:
                    co2_unavailable = True
                else:
                    co2_kg += item_kg * redemption.co2_factor_snapshot

    return {
        'branch_id': branch.pk,
        'food_waste_reduction_kg': rescued_grams / Decimal('1000'),
        'co2_reduction_kg': None if co2_unavailable else co2_kg,
        'co2_available': not co2_unavailable,
        'related_sales_revenue_yen': revenue,
        'coupon_redemption_count': redemption_count,
    }
