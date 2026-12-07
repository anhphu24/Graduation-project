"""Read-only recipe and customer bookmark API representations."""

from rest_framework import serializers

from recipes.models import Recipe, RecipeIngredient, RecipeStep, SavedRecipe

from .store_catalog_serializers import LotPublicSerializer


class RecipeIngredientSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = RecipeIngredient
        fields = ('id', 'product_id', 'product_name', 'quantity_label', 'required',
                  'ingredient_role', 'sort_order')


class RecipeStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = RecipeStep
        fields = ('step_number', 'title', 'description', 'duration_minutes')


class RecipeSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Recipe
        fields = ('id', 'title', 'subtitle', 'description', 'source',
                  'origin_kind', 'cuisine', 'original_dish_name',
                  'reference_title', 'reference_url', 'reference_license',
                  'cook_minutes', 'servings', 'difficulty', 'category_tag', 'created_at')


class RecipeDetailSerializer(RecipeSummarySerializer):
    ingredients = RecipeIngredientSerializer(many=True, read_only=True)
    steps = RecipeStepSerializer(many=True, read_only=True)

    class Meta(RecipeSummarySerializer.Meta):
        fields = RecipeSummarySerializer.Meta.fields + ('instructions', 'ingredients', 'steps')


class PreviewIngredientSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    required = serializers.BooleanField()
    quantity_label = serializers.CharField()
    candidate_lots = LotPublicSerializer(many=True)


class RecipePreviewSerializer(serializers.Serializer):
    recipe = RecipeDetailSerializer()
    branch_id = serializers.IntegerField()
    ingredients = PreviewIngredientSerializer(many=True)
    generated_at = serializers.DateTimeField()


class SavedRecipeSerializer(serializers.ModelSerializer):
    recipe = RecipeSummarySerializer(read_only=True)

    class Meta:
        model = SavedRecipe
        fields = ('recipe', 'saved_at')


class SaveRecipeRequestSerializer(serializers.Serializer):
    recipe_id = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        extra = set(self.initial_data) - set(self.fields)
        if extra:
            raise serializers.ValidationError({key: ['Unexpected field.'] for key in extra})
        return attrs


class RecipePageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = RecipeSummarySerializer(many=True)


class SavedRecipePageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = SavedRecipeSerializer(many=True)
