from django.contrib import admin
from .models import Recipe


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'source', 'is_customer_approved', 'created_at')
    list_filter = ('source', 'is_customer_approved')
    search_fields = ('title',)
