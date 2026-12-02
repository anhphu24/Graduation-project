from decimal import Decimal

from rest_framework import serializers

from coupons.models import CouponTemplate


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict):
            unknown = set(data) - set(self.fields)
            if unknown:
                raise serializers.ValidationError({key: ['Unexpected field.'] for key in unknown})
        return super().to_internal_value(data)


class BranchSettingsSerializer(StrictSerializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
    address = serializers.CharField(max_length=255, trim_whitespace=True, required=False)


class BranchSettingsResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    chain_id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()


class MembershipCreateSerializer(StrictSerializer):
    user_id = serializers.IntegerField(min_value=1)
    scope = serializers.ChoiceField(choices=['branch', 'chain'])
    permission_role = serializers.ChoiceField(choices=['manager', 'editor', 'staff'])


class MembershipResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    user_id = serializers.IntegerField()
    chain_id = serializers.IntegerField()
    branch_id = serializers.IntegerField(allow_null=True)
    scope = serializers.SerializerMethodField()
    permission_role = serializers.CharField(allow_null=True)
    active = serializers.BooleanField()

    def get_scope(self, obj) -> str:
        return 'branch' if obj.branch_id else 'chain'


class MembershipPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = MembershipResultSerializer(many=True)


class CampaignTargetSerializer(StrictSerializer):
    product_id = serializers.IntegerField(min_value=1)
    required_quantity = serializers.IntegerField(min_value=1, max_value=32767)
    required = serializers.BooleanField()
    position = serializers.IntegerField(min_value=0, max_value=32767)


class CampaignWriteSerializer(StrictSerializer):
    code = serializers.CharField(max_length=40, trim_whitespace=True, required=False)
    title = serializers.CharField(max_length=180, trim_whitespace=True, required=False)
    terms = serializers.CharField(allow_blank=False, trim_whitespace=True, required=False)
    discount_kind = serializers.ChoiceField(choices=CouponTemplate.DiscountKind.choices, required=False)
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'), required=False)
    valid_from = serializers.DateTimeField(required=False)
    valid_until = serializers.DateTimeField(required=False)
    active = serializers.BooleanField(required=False)
    recipe_id = serializers.IntegerField(min_value=1, allow_null=True, required=False)
    target_products = CampaignTargetSerializer(many=True, required=False)

    def validate(self, attrs):
        targets = attrs.get('target_products')
        if targets is not None:
            if not targets:
                raise serializers.ValidationError({'target_products': ['At least one target product is required.']})
            ids = [item['product_id'] for item in targets]
            positions = [item['position'] for item in targets]
            if len(ids) != len(set(ids)) or len(positions) != len(set(positions)):
                raise serializers.ValidationError({'target_products': ['Product IDs and positions must be unique.']})
        return attrs


class CampaignResultTargetSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    required_quantity = serializers.IntegerField()
    required = serializers.BooleanField()
    position = serializers.IntegerField()


class CampaignResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    branch_id = serializers.IntegerField()
    code = serializers.CharField()
    title = serializers.CharField()
    terms = serializers.CharField()
    discount_kind = serializers.CharField()
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2)
    valid_from = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    active = serializers.BooleanField()
    published_at = serializers.DateTimeField(allow_null=True)
    recipe_id = serializers.IntegerField(allow_null=True)
    target_products = CampaignResultTargetSerializer(many=True)


class CampaignPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = CampaignResultSerializer(many=True)
