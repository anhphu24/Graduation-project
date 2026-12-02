from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from recipes.models import RecipeSet
from recipes.services import create_recipe_set

from .permissions import IsCustomer
from .recipe_set_serializers import RecipeSetCreateSerializer, RecipeSetOutputSerializer
from .serializers import ApiErrorSerializer


class RecipeSetCreateView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(
        operation_id='create_my_recipe_set',
        request=RecipeSetCreateSerializer,
        responses={201: RecipeSetOutputSerializer, 400: ApiErrorSerializer,
                   401: ApiErrorSerializer, 403: ApiErrorSerializer, 404: ApiErrorSerializer},
    )
    def post(self, request):
        serializer = RecipeSetCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recipe_set = create_recipe_set(customer=request.user, **serializer.validated_data)
        return Response(RecipeSetOutputSerializer(recipe_set).data, status=status.HTTP_201_CREATED)


class RecipeSetDetailView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(
        operation_id='retrieve_my_recipe_set',
        responses={200: RecipeSetOutputSerializer, 401: ApiErrorSerializer,
                   403: ApiErrorSerializer, 404: ApiErrorSerializer},
    )
    def get(self, request, id):
        recipe_set = get_object_or_404(
            RecipeSet.objects.prefetch_related('items'), pk=id, customer=request.user
        )
        return Response(RecipeSetOutputSerializer(recipe_set).data)
