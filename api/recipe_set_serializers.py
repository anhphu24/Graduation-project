from rest_framework import serializers

from recipes.models import RecipeSet, RecipeSetItem


class RecipeSetItemInputSerializer(serializers.Serializer):
    lot_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=32767)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            unexpected = set(data) - set(self.fields)
            if unexpected:
                raise serializers.ValidationError({key: ['Unexpected field.'] for key in unexpected})
        return super().to_internal_value(data)


class RecipeSetCreateSerializer(serializers.Serializer):
    branch_id = serializers.IntegerField(min_value=1)
    recipe_id = serializers.IntegerField(min_value=1)
    items = RecipeSetItemInputSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        unexpected = set(self.initial_data) - set(self.fields)
        if unexpected:
            raise serializers.ValidationError({key: ['Unexpected field.'] for key in unexpected})
        ids = [item['lot_id'] for item in attrs['items']]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({'items': ['A lot may occur only once.']})
        return attrs


class RecipeSetItemOutputSerializer(serializers.ModelSerializer):
    lot_id = serializers.IntegerField(read_only=True)
    shelf_location_snapshot = serializers.SerializerMethodField()

    def get_shelf_location_snapshot(self, item) -> str | None:
        # Keep the response key for existing clients; shelf positions are staff-only.
        return None

    class Meta:
        model = RecipeSetItem
        fields = (
            'id', 'lot_id', 'quantity', 'product_name_snapshot', 'spec_snapshot',
            'jan_snapshot', 'regular_price_snapshot', 'sale_price_snapshot',
            'shelf_location_snapshot',
        )


class RecipeSetOutputSerializer(serializers.ModelSerializer):
    customer_id = serializers.IntegerField(read_only=True)
    branch_id = serializers.IntegerField(read_only=True)
    recipe_id = serializers.IntegerField(read_only=True)
    items = RecipeSetItemOutputSerializer(many=True, read_only=True)

    class Meta:
        model = RecipeSet
        fields = ('id', 'customer_id', 'branch_id', 'recipe_id', 'items', 'created_at')
