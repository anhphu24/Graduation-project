"""Public discovery and branch-scoped store inventory APIs."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.api_services import (
    adjust_store_lot, create_product_master, create_store_lot, update_store_lot, visible_lots_for_branch,
)
from catalog.models import ProductMaster, StoreLot
from stores.models import Branch

from .pagination import SafePageNumberPagination
from .permissions import HasBranchMembership, IsStoreStaff
from .serializers import ApiErrorSerializer
from .store_catalog_serializers import (
    AdjustmentRequestSerializer, StockMovementSerializer,
    BranchPublicSerializer, LotCreateSerializer, LotPublicSerializer,
    LotStaffSerializer, LotUpdateSerializer, PageOfBranchesSerializer,
    PageOfPublicLotsSerializer, PageOfStaffLotsSerializer,
    PageOfStaffProductsSerializer, ProductStaffSerializer,
    ProductCreateSerializer,
)


PAGE = [OpenApiParameter('page', int), OpenApiParameter('page_size', int)]
ERRORS = {400: ApiErrorSerializer, 401: ApiErrorSerializer,
          403: ApiErrorSerializer, 404: ApiErrorSerializer, 409: ApiErrorSerializer}


def _params(request, allowed):
    unexpected = set(request.query_params) - set(allowed) - {'page', 'page_size'}
    if unexpected:
        raise ValidationError({key: ['Unexpected query parameter.'] for key in unexpected})
    for name in ('page', 'page_size'):
        value = request.query_params.get(name)
        if value is not None and (not value.isascii() or not value.isdecimal() or int(value) < 1):
            raise ValidationError({name: ['Expected a positive integer.']})


def _text_param(request, name, max_length):
    value = request.query_params.get(name, '').strip()
    if len(value) > max_length:
        raise ValidationError({name: [f'Maximum length is {max_length}.']})
    return value


def _page(request, view, queryset, serializer):
    paginator = SafePageNumberPagination()
    result = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer(result, many=True).data)


def _branch(branch_id):
    return get_object_or_404(Branch.objects.select_related('chain'), pk=branch_id)


class PublicBranchListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='list_public_branches', parameters=[*PAGE, OpenApiParameter('search', str)],
                   responses={200: PageOfBranchesSerializer, 400: ApiErrorSerializer}, auth=[])
    def get(self, request):
        _params(request, {'search'})
        search = _text_param(request, 'search', 100)
        queryset = Branch.objects.select_related('chain').order_by('id')
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(chain__name__icontains=search) |
                                       Q(address__icontains=search))
        return _page(request, self, queryset, BranchPublicSerializer)


class PublicBranchDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='retrieve_public_branch', responses={200: BranchPublicSerializer, 404: ApiErrorSerializer}, auth=[])
    def get(self, request, branch_id):
        return Response(BranchPublicSerializer(_branch(branch_id)).data)


class PublicLotListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='list_public_lots',
                   parameters=[*PAGE, OpenApiParameter('q', str), OpenApiParameter('category', str)],
                   responses={200: PageOfPublicLotsSerializer, 400: ApiErrorSerializer, 404: ApiErrorSerializer}, auth=[])
    def get(self, request, branch_id):
        _branch(branch_id)
        _params(request, {'q', 'category'})
        q = _text_param(request, 'q', 100)
        category = _text_param(request, 'category', 80)
        queryset = visible_lots_for_branch(branch_id)
        if q:
            queryset = queryset.filter(Q(product__name__icontains=q) | Q(product__description__icontains=q) |
                                       Q(product__jan__iexact=q))
        if category:
            queryset = queryset.filter(product__category=category)
        return _page(request, self, queryset.order_by('expiry_date', 'id'), LotPublicSerializer)


class PublicLotDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='retrieve_public_lot', responses={200: LotPublicSerializer, 404: ApiErrorSerializer}, auth=[])
    def get(self, request, branch_id, lot_id):
        _branch(branch_id)
        lot = get_object_or_404(visible_lots_for_branch(branch_id), pk=lot_id)
        return Response(LotPublicSerializer(lot).data)


class StaffLotListView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='list_branch_inventory_lots',
                   parameters=[*PAGE, OpenApiParameter('q', str), OpenApiParameter('active', bool)],
                   responses={200: PageOfStaffLotsSerializer, **ERRORS})
    def get(self, request, branch_id):
        _params(request, {'q', 'active'})
        q = _text_param(request, 'q', 100)
        active = request.query_params.get('active')
        if active is not None and active.lower() not in {'true', 'false'}:
            raise ValidationError({'active': ['Expected true or false.']})
        queryset = StoreLot.objects.filter(branch_id=branch_id).select_related('product').prefetch_related('product__images').order_by('id')
        if q:
            queryset = queryset.filter(Q(lot_code__icontains=q) | Q(product__name__icontains=q) |
                                       Q(product__jan__iexact=q))
        if active is not None:
            queryset = queryset.filter(active=active.lower() == 'true')
        return _page(request, self, queryset, LotStaffSerializer)

    @extend_schema(operation_id='create_branch_inventory_lot', request=LotCreateSerializer,
                   responses={201: LotStaffSerializer, **ERRORS})
    def post(self, request, branch_id):
        serializer = LotCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lot = create_store_lot(staff=request.user, branch_id=branch_id, data=serializer.validated_data)
        return Response(LotStaffSerializer(lot).data, status=201)


class StaffLotDetailView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='retrieve_branch_inventory_lot', responses={200: LotStaffSerializer, **ERRORS})
    def get(self, request, branch_id, lot_id):
        lot = get_object_or_404(StoreLot.objects.select_related('product').prefetch_related('product__images'),
                                pk=lot_id, branch_id=branch_id)
        return Response(LotStaffSerializer(lot).data)

    @extend_schema(operation_id='update_branch_inventory_lot', request=LotUpdateSerializer,
                   responses={200: LotStaffSerializer, **ERRORS})
    def patch(self, request, branch_id, lot_id):
        serializer = LotUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data:
            raise ValidationError({'non_field_errors': ['Provide at least one field to update.']})
        lot = update_store_lot(staff=request.user, branch_id=branch_id, lot_id=lot_id,
                               data=serializer.validated_data)
        return Response(LotStaffSerializer(lot).data)


class StaffLotAdjustmentView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='adjust_branch_inventory_lot', request=AdjustmentRequestSerializer,
                   responses={200: StockMovementSerializer, 201: StockMovementSerializer, **ERRORS})
    def post(self, request, branch_id, lot_id):
        serializer = AdjustmentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movement, created = adjust_store_lot(
            staff=request.user, branch_id=branch_id, lot_id=lot_id, **serializer.validated_data,
        )
        return Response(StockMovementSerializer(movement).data, status=201 if created else 200)

class StaffProductListView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='list_branch_chain_products',
                   parameters=[*PAGE, OpenApiParameter('q', str), OpenApiParameter('jan', str)],
                   responses={200: PageOfStaffProductsSerializer, **ERRORS})
    def get(self, request, branch_id):
        _params(request, {'q', 'jan'})
        branch = _branch(branch_id)
        q = _text_param(request, 'q', 100)
        jan = _text_param(request, 'jan', 13)
        if jan and (len(jan) not in {8, 13} or not jan.isascii() or not jan.isdecimal()):
            raise ValidationError({'jan': ['JAN must contain 8 or 13 ASCII digits.']})
        queryset = ProductMaster.objects.filter(chain=branch.chain).prefetch_related('images').order_by('id')
        if q:
            queryset = queryset.filter(Q(name__icontains=q) | Q(description__icontains=q) |
                                       Q(spec__icontains=q))
        if jan:
            queryset = queryset.filter(jan=jan)
        return _page(request, self, queryset, ProductStaffSerializer)

    @extend_schema(operation_id='create_branch_chain_product', request=ProductCreateSerializer,
                   responses={201: ProductStaffSerializer, **ERRORS})
    def post(self, request, branch_id):
        serializer = ProductCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = create_product_master(staff=request.user, branch_id=branch_id, data=serializer.validated_data)
        return Response(ProductStaffSerializer(product).data, status=201)
