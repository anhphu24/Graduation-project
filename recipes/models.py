from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Recipe(models.Model):
    class Source(models.TextChoices):
        AI = 'ai', 'AI suggestion'
        EDITORIAL = 'editorial', 'Editorial'

    class OriginKind(models.TextChoices):
        DISCOVERED = 'discovered', 'Verified external reference'
        ADAPTED = 'adapted', 'AI adaptation of a referenced recipe'
        AI_ORIGINAL = 'ai_original', 'Original AI draft'

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    instructions = models.TextField()
    source = models.CharField(max_length=12, choices=Source.choices)
    origin_kind = models.CharField(max_length=20, choices=OriginKind.choices, null=True, blank=True)
    cuisine = models.CharField(max_length=80, null=True, blank=True)
    original_dish_name = models.CharField(max_length=180, null=True, blank=True)
    reference_title = models.CharField(max_length=180, null=True, blank=True)
    reference_url = models.URLField(max_length=500, null=True, blank=True)
    reference_license = models.CharField(max_length=80, null=True, blank=True)
    is_customer_approved = models.BooleanField(default=False)
    generated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    subtitle = models.CharField(max_length=200, null=True, blank=True)
    image_storage_key = models.CharField(max_length=500, null=True, blank=True)
    cook_minutes = models.SmallIntegerField(null=True, blank=True)
    servings = models.SmallIntegerField(null=True, blank=True)
    difficulty = models.CharField(max_length=20, null=True, blank=True)
    category_tag = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(cook_minutes__gte=0), name='recipes_cook_minutes_nonnegative'),
            models.CheckConstraint(condition=Q(servings__gt=0), name='recipes_servings_positive'),
        ]

    def clean(self):
        super().clean()
        if self.is_customer_approved and self.origin_kind in {
            self.OriginKind.DISCOVERED, self.OriginKind.ADAPTED,
        }:
            missing = [
                field for field in ('original_dish_name', 'reference_title',
                                    'reference_url', 'reference_license')
                if not (getattr(self, field) or '').strip()
            ]
            if missing:
                raise ValidationError({
                    field: 'Referenced recipes require verified attribution before approval.'
                    for field in missing
                })

    def __str__(self):
        return self.title


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='ingredients')
    product = models.ForeignKey('catalog.ProductMaster', on_delete=models.PROTECT, related_name='recipe_ingredients')
    quantity_label = models.CharField(max_length=80, blank=True)
    required = models.BooleanField(default=True)
    ingredient_role = models.CharField(max_length=20, null=True, blank=True)
    sort_order = models.SmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['recipe', 'product'], name='recipes_unique_ingredient'),
            models.CheckConstraint(condition=Q(sort_order__gte=0), name='recipes_ingredient_order_nonnegative'),
        ]

    def save(self, *args, **kwargs):
        if self._state.adding and not (self.ingredient_role or '').strip():
            raise ValidationError({'ingredient_role': 'New recipe ingredients require a role.'})
        return super().save(*args, **kwargs)


class RecipeSet(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='recipe_sets')
    branch = models.ForeignKey('stores.Branch', on_delete=models.PROTECT, related_name='recipe_sets')
    recipe = models.ForeignKey(Recipe, on_delete=models.PROTECT, related_name='sets')
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.customer_id and not self.customer.is_active:
            raise ValidationError({'customer': 'Customer must be active.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class RecipeSetItem(models.Model):
    recipe_set = models.ForeignKey(RecipeSet, on_delete=models.CASCADE, related_name='items')
    lot = models.ForeignKey('catalog.StoreLot', on_delete=models.PROTECT, related_name='recipe_set_items')
    quantity = models.PositiveSmallIntegerField(default=1)
    product_name_snapshot = models.CharField(max_length=180, null=True, blank=True)
    spec_snapshot = models.CharField(max_length=180, null=True, blank=True)
    jan_snapshot = models.CharField(max_length=13, null=True, blank=True)
    regular_price_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    sale_price_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    shelf_location_snapshot = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['recipe_set', 'lot'], name='recipes_unique_set_lot'),
            models.CheckConstraint(condition=Q(quantity__gt=0), name='recipes_set_quantity_positive'),
            models.CheckConstraint(condition=Q(sale_price_snapshot__gte=0) & Q(sale_price_snapshot__lte=F('regular_price_snapshot')), name='recipes_set_snapshot_price_valid'),
        ]

    def clean(self):
        super().clean()
        if self._state.adding:
            missing = [
                field for field in ('regular_price_snapshot', 'sale_price_snapshot')
                if getattr(self, field) is None
            ]
            if not (self.product_name_snapshot or '').strip():
                missing.append('product_name_snapshot')
            if missing:
                raise ValidationError({field: 'Required for new recipe-set items.' for field in missing})
        if self.recipe_set_id and self.lot_id and self.recipe_set.branch_id != self.lot.branch_id:
            raise ValidationError({'lot': 'Lot must belong to the selected branch.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class RecipeStep(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='steps')
    step_number = models.SmallIntegerField()
    title = models.CharField(max_length=180)
    description = models.TextField()
    duration_minutes = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['step_number', 'id']
        constraints = [
            models.UniqueConstraint(fields=['recipe', 'step_number'], name='recipes_unique_step_number'),
            models.CheckConstraint(condition=Q(step_number__gt=0), name='recipes_step_number_positive'),
            models.CheckConstraint(condition=Q(duration_minutes__gte=0), name='recipes_step_duration_nonnegative'),
        ]


class SavedRecipe(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='saved_recipes')
    recipe = models.ForeignKey(Recipe, on_delete=models.PROTECT, related_name='saved_by_customers')
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['customer', 'recipe'], name='recipes_unique_saved_recipe')
        ]
