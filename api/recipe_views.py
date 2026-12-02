"""Persisted recipe discovery, ingredient previews and customer bookmarks."""

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.api_services import visible_lots_for_branch
from recipes.api_services import public_recipes
from recipes.models import Recipe, RecipeIngredient, SavedRecipe
from stores.models import Branch

from .errors import Conflict
from .pagination import SafePageNumberPagination
from .permissions import IsCustomer
from .recipe_serializers import (
    RecipeDetailSerializer, RecipePageSerializer, RecipePreviewSerializer,
    RecipeSummarySerializer,
    SavedRecipePageSerializer, SavedRecipeSerializer, SaveRecipeRequestSerializer,
)
from .serializers import ApiErrorSerializer
from .store_catalog_serializers import LotPublicSerializer


PAGE = [OpenApiParameter('page', int), OpenApiParameter('page_size', int)]
ERRORS = {400: ApiErrorSerializer, 401: ApiErrorSerializer,
          403: ApiErrorSerializer, 404: ApiErrorSerializer, 409: ApiErrorSerializer}


def _validate_query(request, allowed):
    unknown = set(request.query_params) - set(allowed) - {'page', 'page_size'}
    if unknown:
        raise ValidationError({key: ['Unexpected query parameter.'] for key in unknown})
    for key in ('page', 'page_size'):
        raw = request.query_params.get(key)
        if raw is not None and (not raw.isascii() or not raw.isdecimal() or int(raw) < 1):
            raise ValidationError({key: ['Expected a positive integer.']})


def _paginate(view, request, queryset, serializer):
    paginator = SafePageNumberPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer(page, many=True).data)


class PublicRecipeListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='list_public_recipes',
                   parameters=[*PAGE, OpenApiParameter('q', str),
                               OpenApiParameter('source', str, enum=['ai', 'editorial'])],
                   responses={200: RecipePageSerializer, 400: ApiErrorSerializer,
                              404: ApiErrorSerializer}, auth=[])
    def get(self, request, branch_id):
        get_object_or_404(Branch, pk=branch_id)
        _validate_query(request, {'q', 'source'})
        query = request.query_params.get('q', '').strip()
        if len(query) > 100:
            raise ValidationError({'q': ['Maximum length is 100.']})
        source = request.query_params.get('source')
        if source is not None and source not in Recipe.Source.values:
            raise ValidationError({'source': ['Expected ai or editorial.']})

        available_products = visible_lots_for_branch(branch_id).values('product_id')
        missing_required = RecipeIngredient.objects.filter(
            recipe_id=OuterRef('pk'), required=True,
        ).exclude(product_id__in=available_products)
        recipes = public_recipes().filter(
            ingredients__product_id__in=available_products,
        ).annotate(missing_required=Exists(missing_required)).filter(missing_required=False)
        if query:
            recipes = recipes.filter(Q(title__icontains=query) | Q(description__icontains=query) |
                                     Q(ingredients__product__name__icontains=query))
        if source:
            recipes = recipes.filter(source=source)
        return _paginate(self, request, recipes.order_by('-created_at', '-id').distinct(),
                         RecipeSummarySerializer)


class PublicRecipeDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='retrieve_public_recipe',
                   responses={200: RecipeDetailSerializer, 404: ApiErrorSerializer}, auth=[])
    def get(self, request, recipe_id):
        recipe = get_object_or_404(
            public_recipes().prefetch_related('ingredients__product', 'steps'), pk=recipe_id,
        )
        return Response(RecipeDetailSerializer(recipe).data)


class PublicRecipePreviewView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='preview_branch_recipe',
                   responses={200: RecipePreviewSerializer, 404: ApiErrorSerializer}, auth=[])
    def get(self, request, branch_id, recipe_id):
        get_object_or_404(Branch, pk=branch_id)
        recipe = get_object_or_404(
            public_recipes().prefetch_related('ingredients__product', 'steps'), pk=recipe_id,
        )
        lots_by_product = {}
        for lot in visible_lots_for_branch(branch_id).filter(
            product_id__in=recipe.ingredients.values('product_id'),
        ).order_by('expiry_date', 'id'):
            lots_by_product.setdefault(lot.product_id, []).append(lot)
        ingredients = [
            {'product_id': ingredient.product_id, 'required': ingredient.required,
             'quantity_label': ingredient.quantity_label,
             'candidate_lots': LotPublicSerializer(
                 lots_by_product.get(ingredient.product_id, []), many=True,
             ).data}
            for ingredient in recipe.ingredients.all().order_by('sort_order', 'id')
        ]
        if any(ingredient['required'] and not ingredient['candidate_lots']
               for ingredient in ingredients):
            raise Conflict('A required ingredient is no longer available at this branch.')
        return Response({
            'recipe': RecipeDetailSerializer(recipe).data,
            'branch_id': branch_id,
            'ingredients': ingredients,
            'generated_at': timezone.now(),
        })


class SavedRecipeListView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(operation_id='list_my_saved_recipes', parameters=PAGE,
                   responses={200: SavedRecipePageSerializer, **ERRORS})
    def get(self, request):
        _validate_query(request, set())
        queryset = SavedRecipe.objects.filter(
            customer=request.user, recipe__in=public_recipes(),
        ).select_related('recipe').order_by('-saved_at', '-id')
        return _paginate(self, request, queryset, SavedRecipeSerializer)

    @extend_schema(operation_id='save_my_recipe', request=SaveRecipeRequestSerializer,
                   responses={201: SavedRecipeSerializer, **ERRORS})
    def post(self, request):
        serializer = SaveRecipeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recipe = get_object_or_404(public_recipes(), pk=serializer.validated_data['recipe_id'])
        try:
            with transaction.atomic():
                saved, created = SavedRecipe.objects.get_or_create(
                    customer=request.user, recipe=recipe,
                )
        except IntegrityError:
            raise Conflict('Recipe is already saved.') from None
        if not created:
            raise Conflict('Recipe is already saved.')
        return Response(SavedRecipeSerializer(saved).data, status=201)


class SavedRecipeDetailView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(operation_id='delete_my_saved_recipe', request=None,
                   responses={204: None, **ERRORS})
    def delete(self, request, recipe_id):
        saved = get_object_or_404(SavedRecipe, customer=request.user, recipe_id=recipe_id)
        saved.delete()
        return Response(status=204)
