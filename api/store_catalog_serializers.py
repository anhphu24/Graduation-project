"""Explicit branch, product and inventory HTTP representations."""

from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from catalog.models import ProductImage, ProductMaster, StoreLot
from catalog.pricing import effective_lot_price
from stores.models import Branch


def _display_price(obj):
    if not hasattr(obj, '_effective_display_price'):
        obj._effective_display_price = effective_lot_price(obj)
    return obj._effective_display_price


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict):
            unexpected = set(data) - set(self.fields)
            if unexpected:
                raise serializers.ValidationError({key: ['Unexpected field.'] for key in unexpected})
        return super().to_internal_value(data)


class BranchPublicSerializer(serializers.ModelSerializer):
    chain_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Branch
        fields = (
            'id', 'chain_id', 'name', 'address', 'phone', 'open_time', 'close_time',
            'latitude', 'longitude',
        )


class ProductImageMetadataSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ('id', 'alt_text', 'position', 'width', 'height')


class ProductPublicSerializer(serializers.ModelSerializer):
    chain_id = serializers.IntegerField(read_only=True)
    images = ProductImageMetadataSerializer(many=True, read_only=True)

    class Meta:
        model = ProductMaster
        fields = (
            'id', 'chain_id', 'name', 'description', 'category', 'jan',
            'storage', 'allergens', 'spec', 'origin', 'net_weight_grams', 'images',
        )


class ProductStaffSerializer(ProductPublicSerializer):
    class Meta(ProductPublicSerializer.Meta):
        fields = ProductPublicSerializer.Meta.fields + (
            'default_price_ex_tax', 'tax_rate_percent', 'stock_unit',
            'default_recipe_role', 'active',
        )


class LotPublicSerializer(serializers.ModelSerializer):
    branch_id = serializers.IntegerField(read_only=True)
    product = ProductPublicSerializer(read_only=True)
    availability = serializers.SerializerMethodField()
    effective_unit_price = serializers.SerializerMethodField()
    time_sale_window_id = serializers.SerializerMethodField()

    class Meta:
        model = StoreLot
        fields = (
            'id', 'branch_id', 'product', 'regular_price', 'sale_price',
            'expiry_date', 'date_kind', 'availability', 'effective_unit_price', 'time_sale_window_id',
        )

    def get_availability(self, obj) -> str:
        return 'CURRENTLY_LISTED'

    @extend_schema_field(serializers.DecimalField(max_digits=10, decimal_places=2))
    def get_effective_unit_price(self, obj):
        return str(_display_price(obj).unit_price.quantize(Decimal('0.01')))

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_time_sale_window_id(self, obj):
        return _display_price(obj).time_sale_window_id


class LotStaffSerializer(serializers.ModelSerializer):
    branch_id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(read_only=True)
    product = ProductStaffSerializer(read_only=True)
    effective_unit_price = serializers.SerializerMethodField()
    time_sale_window_id = serializers.SerializerMethodField()

    class Meta:
        model = StoreLot
        fields = (
            'id', 'branch_id', 'product_id', 'product', 'lot_code', 'quantity',
            'regular_price', 'sale_price', 'expiry_date', 'expiry_time',
            'date_kind', 'active', 'shelf_location', 'waste_reduction_eligible',
            'recommendation_enabled', 'featured_rank', 'effective_unit_price', 'time_sale_window_id',
        )

    @extend_schema_field(serializers.DecimalField(max_digits=10, decimal_places=2))
    def get_effective_unit_price(self, obj):
        return str(_display_price(obj).unit_price.quantize(Decimal('0.01')))

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_time_sale_window_id(self, obj):
        return _display_price(obj).time_sale_window_id


class AdjustmentRequestSerializer(StrictSerializer):
    request_key = serializers.UUIDField()
    quantity_delta = serializers.IntegerField()
    reason = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)

    def validate_quantity_delta(self, value):
        if value == 0:
            raise serializers.ValidationError('Quantity change must be nonzero.')
        return value


class StockMovementSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    lot_id = serializers.IntegerField()
    branch_id = serializers.IntegerField()
    quantity_delta = serializers.IntegerField()
    quantity_before = serializers.IntegerField()
    quantity_after = serializers.IntegerField()
    kind = serializers.CharField()
    reason = serializers.CharField()
    request_key = serializers.UUIDField(allow_null=True)
    created_at = serializers.DateTimeField()


class LotCreateSerializer(StrictSerializer):
    product_id = serializers.IntegerField(min_value=1)
    lot_code = serializers.CharField(max_length=80, trim_whitespace=True, allow_blank=False)
    quantity = serializers.IntegerField(min_value=0)
    regular_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    sale_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    expiry_date = serializers.DateField()
    expiry_time = serializers.TimeField(required=False, allow_null=True)
    date_kind = serializers.ChoiceField(choices=StoreLot.DateKind.choices)
    active = serializers.BooleanField(required=False, default=True)
    shelf_location = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)
    waste_reduction_eligible = serializers.BooleanField(required=False, default=False)
    recommendation_enabled = serializers.BooleanField(required=False, default=True)
    featured_rank = serializers.IntegerField(required=False, min_value=0, allow_null=True)

    def validate(self, attrs):
        if attrs['sale_price'] > attrs['regular_price']:
            raise serializers.ValidationError({'sale_price': ['Sale price cannot exceed regular price.']})
        return attrs


class LotUpdateSerializer(StrictSerializer):
    quantity = serializers.IntegerField(min_value=0, required=False)
    regular_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    sale_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    expiry_date = serializers.DateField(required=False)
    expiry_time = serializers.TimeField(required=False, allow_null=True)
    date_kind = serializers.ChoiceField(choices=StoreLot.DateKind.choices, required=False)
    active = serializers.BooleanField(required=False)
    shelf_location = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)
    waste_reduction_eligible = serializers.BooleanField(required=False)
    recommendation_enabled = serializers.BooleanField(required=False)
    featured_rank = serializers.IntegerField(required=False, min_value=0, allow_null=True)


class ProductCreateSerializer(StrictSerializer):
    name = serializers.CharField(max_length=180, trim_whitespace=True, allow_blank=False)
    description = serializers.CharField(required=False, allow_blank=True)
    category = serializers.CharField(max_length=80, required=False, allow_blank=True)
    jan = serializers.CharField(max_length=13, min_length=8, trim_whitespace=True, allow_blank=False)
    storage = serializers.ChoiceField(choices=ProductMaster.Storage.choices)
    allergens = serializers.ListField(child=serializers.CharField(max_length=100), required=False)
    spec = serializers.CharField(max_length=180, required=False, allow_blank=True, allow_null=True)
    net_weight_grams = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'),
                                                required=False, allow_null=True)
    origin = serializers.CharField(max_length=180, required=False, allow_blank=True, allow_null=True)
    default_price_ex_tax = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0,
                                                    required=False, allow_null=True)
    tax_rate_percent = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0,
                                                max_value=100, required=False, allow_null=True)
    stock_unit = serializers.CharField(max_length=20, trim_whitespace=True, allow_blank=False)
    default_recipe_role = serializers.CharField(max_length=20, required=False, allow_blank=True,
                                                allow_null=True)
    active = serializers.BooleanField(required=False, default=True)

    def validate_jan(self, value):
        if len(value) not in {8, 13} or not value.isascii() or not value.isdecimal():
            raise serializers.ValidationError('JAN must contain exactly 8 or 13 ASCII digits.')
        return value


class PageOfBranchesSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = BranchPublicSerializer(many=True)


class PageOfPublicLotsSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = LotPublicSerializer(many=True)


class PageOfStaffLotsSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = LotStaffSerializer(many=True)


class PageOfStaffProductsSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ProductStaffSerializer(many=True)
