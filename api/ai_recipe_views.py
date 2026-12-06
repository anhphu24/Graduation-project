"""Server-side AI ranking and private staff draft generation."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from recipes.ai_service import (
    InvalidAIResponse, ProviderUnavailable, create_draft, recommend,
)
from stores.models import Branch
from stores.permissions import has_branch_role

from .errors import ServiceUnavailable
from .permissions import IsCustomer, IsStoreStaff
from .recipe_serializers import RecipeSummarySerializer
from .serializers import ApiErrorSerializer


class AIRequestThrottle(SimpleRateThrottle):
    scope = 'ai_recipe'
    rate = '6/min'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': request.user.pk}


class AIRecipeRequestSerializer(serializers.Serializer):
    product_ids = serializers.ListField(child=serializers.IntegerField(min_value=1),
                                        max_length=12, required=False, default=list)

    def validate(self, attrs):
        if set(self.initial_data) != set(self.initial_data).intersection(self.fields):
            raise serializers.ValidationError('Unexpected request field.')
        ids = attrs['product_ids']
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({'product_ids': ['Duplicate product IDs are not allowed.']})
        return attrs


class AIDraftRequestSerializer(AIRecipeRequestSerializer):
    product_ids = serializers.ListField(child=serializers.IntegerField(min_value=1),
                                        max_length=12, min_length=1)


class AIRecommendationSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=['live_ai', 'stored_fallback'])
    recipes = RecipeSummarySerializer(many=True)
    message = serializers.CharField(allow_null=True)


class AIDraftResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    source = serializers.CharField()
    is_customer_approved = serializers.BooleanField()


class AIRecommendationView(APIView):
    permission_classes = [IsAuthenticated, IsCustomer]
    throttle_classes = [AIRequestThrottle]

    @extend_schema(operation_id='recommend_recipes_with_ai',
                   request=AIRecipeRequestSerializer,
                   responses={200: AIRecommendationSerializer, 400: ApiErrorSerializer,
                              401: ApiErrorSerializer, 403: ApiErrorSerializer,
                              404: ApiErrorSerializer, 429: ApiErrorSerializer})
    def post(self, request, branch_id):
        get_object_or_404(Branch, pk=branch_id)
        if len(request.body) > 4096:
            raise ValidationError({'detail': ['Request body is too large.']})
        serializer = AIRecipeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            mode, recipes, message = recommend(branch_id, serializer.validated_data['product_ids'])
        except ValueError as error:
            raise ValidationError({'product_ids': [str(error)]}) from error
        return Response({'mode': mode, 'recipes': RecipeSummarySerializer(recipes, many=True).data,
                         'message': message})


class AIDraftGenerationView(APIView):
    permission_classes = [IsAuthenticated, IsStoreStaff]
    throttle_classes = [AIRequestThrottle]

    @extend_schema(operation_id='generate_private_ai_recipe_draft',
                   request=AIDraftRequestSerializer,
                   responses={201: AIDraftResultSerializer, 400: ApiErrorSerializer,
                              401: ApiErrorSerializer, 403: ApiErrorSerializer,
                              404: ApiErrorSerializer, 429: ApiErrorSerializer,
                              503: ApiErrorSerializer})
    def post(self, request, branch_id):
        branch = get_object_or_404(Branch, pk=branch_id)
        if len(request.body) > 4096:
            raise ValidationError({'detail': ['Request body is too large.']})
        if not has_branch_role(request.user, branch, {'manager', 'editor'}):
            raise PermissionDenied('Recipe generation requires an active manager or editor membership.')
        serializer = AIDraftRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            recipe = create_draft(branch_id, serializer.validated_data['product_ids'])
        except ValueError as error:
            raise ValidationError({'product_ids': [str(error)]}) from error
        except (ProviderUnavailable, InvalidAIResponse):
            raise ServiceUnavailable('AIレシピの生成を利用できません。') from None
        return Response({'id': recipe.pk, 'source': recipe.source,
                         'is_customer_approved': recipe.is_customer_approved},
                        status=status.HTTP_201_CREATED)
