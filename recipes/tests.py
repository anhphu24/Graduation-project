"""Database checks for recipe steps and customer bookmarks."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Recipe, RecipeStep, SavedRecipe


class RecipeSchemaTests(TestCase):
    def test_step_order_and_saved_recipe_are_unique(self):
        recipe = Recipe.objects.create(title='Soup', instructions='Cook', source=Recipe.Source.EDITORIAL)
        RecipeStep.objects.create(recipe=recipe, step_number=1, title='Prepare', description='Wash')
        with self.assertRaises(IntegrityError), transaction.atomic():
            RecipeStep.objects.create(recipe=recipe, step_number=1, title='Duplicate', description='Wash')
        customer = get_user_model().objects.create_user(username='recipe-customer')
        SavedRecipe.objects.create(customer=customer, recipe=recipe)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SavedRecipe.objects.create(customer=customer, recipe=recipe)
