"""HTTP shapes for public offers, customer vouchers and cashier confirmation."""

from rest_framework import serializers

from coupons.models import CouponRedemption

from .recipe_set_serializers import RecipeSetCreateSerializer, RecipeSetOutputSerializer


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict):
            unexpected = set(data) - set(self.fields)
            if unexpected:
                raise serializers.ValidationError({name: ['Unexpected field.'] for name in unexpected})
        return super().to_internal_value(data)


class TargetProductSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    required_quantity = serializers.IntegerField()
    required = serializers.BooleanField()


class TemplateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    branch_id = serializers.IntegerField()
    code = serializers.CharField(allow_null=True)
    title = serializers.CharField()
    terms = serializers.CharField()
    discount_kind = serializers.CharField()
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2)
    valid_from = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    recipe_id = serializers.IntegerField(allow_null=True)
    min_required_items = serializers.IntegerField(allow_null=True)
    target_products = TargetProductSerializer(many=True)


class PaginatedTemplateSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = TemplateSerializer(many=True)


class CouponSerializer(serializers.Serializer):
    token = serializers.UUIDField()
    template_id = serializers.IntegerField()
    recipe_set_id = serializers.IntegerField(allow_null=True)
    branch_id = serializers.IntegerField()
    chain_name = serializers.CharField()
    branch_name = serializers.CharField()
    title = serializers.CharField()
    terms = serializers.CharField()
    discount_kind = serializers.CharField()
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2)
    issued_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    status = serializers.SerializerMethodField()

    def get_status(self, obj) -> str:
        from django.utils import timezone

        if CouponRedemption.objects.filter(coupon_id=obj.pk).exists():
            return 'USED'
        if timezone.now() >= obj.expires_at:
            return 'EXPIRED'
        return 'ACQUIRED'


class PaginatedCouponSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = CouponSerializer(many=True)


class CouponIssueRequestSerializer(StrictSerializer):
    template_id = serializers.IntegerField(min_value=1)
    recipe_set_id = serializers.IntegerField(min_value=1)


class CouponAcquisitionRequestSerializer(RecipeSetCreateSerializer):
    template_id = serializers.IntegerField(min_value=1)


class CouponAcquisitionResponseSerializer(serializers.Serializer):
    coupon = CouponSerializer()
    recipe_set = RecipeSetOutputSerializer()


class VerifyRequestSerializer(StrictSerializer):
    token = serializers.UUIDField()


class ExpectedItemSerializer(serializers.Serializer):
    recipe_set_item_id = serializers.IntegerField()
    product_id = serializers.IntegerField()
    product_name = serializers.CharField()
    selected_quantity = serializers.IntegerField()
    required_quantity = serializers.IntegerField()
    required = serializers.BooleanField()
    eligible = serializers.BooleanField()
    candidate_lots = serializers.ListField(child=serializers.DictField(), required=False)


class VerifyResponseSerializer(serializers.Serializer):
    coupon = CouponSerializer()
    verification_status = serializers.CharField()
    expected_items = ExpectedItemSerializer(many=True)


class PurchaseLineRequestSerializer(StrictSerializer):
    recipe_set_item_id = serializers.IntegerField(min_value=1)
    verified_quantity = serializers.IntegerField(min_value=1)
    confirmed_unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    confirmed_lot_id = serializers.IntegerField(min_value=1, required=False)


class RedemptionRequestSerializer(StrictSerializer):
    request_key = serializers.UUIDField()
    applied_discount_amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    verified_at = serializers.DateTimeField()
    items = PurchaseLineRequestSerializer(many=True, allow_empty=False)


class RedemptionLineSerializer(serializers.Serializer):
    recipe_set_item_id = serializers.IntegerField()
    verified_quantity = serializers.IntegerField()
    confirmed_unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    confirmed_lot_id = serializers.IntegerField(allow_null=True)
    base_sale_price_snapshot = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
    time_sale_discount_snapshot = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
    price_calculated_at = serializers.DateTimeField(allow_null=True)
    unit_weight_grams_snapshot = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
    waste_reduction_eligible_snapshot = serializers.BooleanField()


class RedemptionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    coupon_token = serializers.UUIDField(source='coupon.token')
    branch_id = serializers.IntegerField()
    redeemed_at = serializers.DateTimeField()
    verified_at = serializers.DateTimeField()
    applied_discount_amount = serializers.DecimalField(max_digits=10, decimal_places=2)
    co2_factor_snapshot = serializers.DecimalField(max_digits=8, decimal_places=4, allow_null=True)
    items = RedemptionLineSerializer(many=True)
