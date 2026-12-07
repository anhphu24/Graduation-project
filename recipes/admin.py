from django.contrib import admin
from .models import Recipe, RecipeIngredient, RecipeStep


class RecipeIngredientReviewInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 0
    fields = ('product', 'quantity_label', 'required', 'ingredient_role', 'sort_order')
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class RecipeStepReviewInline(admin.TabularInline):
    model = RecipeStep
    extra = 0
    fields = ('step_number', 'title', 'description', 'duration_minutes')
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'source', 'origin_kind', 'cuisine',
                    'is_customer_approved', 'created_at')
    list_filter = ('source', 'origin_kind', 'is_customer_approved')
    search_fields = ('title',)
    inlines = (RecipeIngredientReviewInline, RecipeStepReviewInline)
