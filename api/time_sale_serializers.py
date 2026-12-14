from decimal import Decimal

from rest_framework import serializers

from stores.models import TimeSaleWindow

from .store_catalog_serializers import StrictSerializer


class TimeSaleWriteSerializer(StrictSerializer):
    lot_id = serializers.IntegerField(min_value=1)
    label = serializers.CharField(max_length=100)
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    effective_from = serializers.DateField()
    effective_until = serializers.DateField()
    discount_kind = serializers.ChoiceField(choices=TimeSaleWindow.DiscountKind.choices)
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'))
    position = serializers.IntegerField()
    active = serializers.BooleanField()


class TimeSalePatchSerializer(TimeSaleWriteSerializer):
    lot_id = serializers.IntegerField(min_value=1, required=False)
    label = serializers.CharField(max_length=100, required=False)
    start_time = serializers.TimeField(required=False)
    end_time = serializers.TimeField(required=False)
    effective_from = serializers.DateField(required=False)
    effective_until = serializers.DateField(required=False)
    discount_kind = serializers.ChoiceField(choices=TimeSaleWindow.DiscountKind.choices, required=False)
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'), required=False)
    position = serializers.IntegerField(required=False)
    active = serializers.BooleanField(required=False)


class TimeSaleOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeSaleWindow
        fields = ('id', 'branch_id', 'lot_id', 'label', 'start_time', 'end_time',
                  'effective_from', 'effective_until', 'discount_kind', 'discount_value',
                  'position', 'active')
