"""Customer-visible recipe selection shared by discovery and bookmarks."""

from .models import Recipe


def public_recipes():
    # Approved, complete records may come from either editorial or AI sources.
    # Existing unreviewed records remain private by default.
    return Recipe.objects.filter(
        is_customer_approved=True,
        source__in=(Recipe.Source.EDITORIAL, Recipe.Source.AI),
        ingredients__isnull=False,
    ).exclude(title__regex=r'^\s*$').exclude(instructions__regex=r'^\s*$').distinct()
