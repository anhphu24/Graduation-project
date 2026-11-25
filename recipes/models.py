from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Recipe(models.Model):
    class Source(models.TextChoices):
        AI = 'ai', 'AI suggestion'
        EDITORIAL = 'editorial', 'Editorial'

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    instructions = models.TextField()
    source = models.CharField(max_length=12, choices=Source.choices)
    generated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='ingredients')
    product = models.ForeignKey('catalog.ProductMaster', on_delete=models.PROTECT, related_name='recipe_ingredients')
    quantity_label = models.CharField(max_length=80, blank=True)
    required = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['recipe', 'product'], name='recipes_unique_ingredient')]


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

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['recipe_set', 'lot'], name='recipes_unique_set_lot'),
            models.CheckConstraint(condition=Q(quantity__gt=0), name='recipes_set_quantity_positive'),
        ]

    def clean(self):
        super().clean()
        if self.recipe_set_id and self.lot_id and self.recipe_set.branch_id != self.lot.branch_id:
            raise ValidationError({'lot': 'Lot must belong to the selected branch.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
