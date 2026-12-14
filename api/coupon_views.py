"""Recipe-set coupon reads and manual cashier confirmation endpoints."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from coupons.api_services import (
    acquire_recipe_set_coupon, issue_recipe_set_coupon, redeem_verified_coupon, verify_coupon,
)
from coupons.models import CouponTemplate, CustomerCoupon
from stores.models import Branch
from catalog.api_services import visible_lots_for_branch
from catalog.pricing import effective_lot_price

from .coupon_serializers import (
    CouponAcquisitionRequestSerializer, CouponAcquisitionResponseSerializer,
    CouponIssueRequestSerializer, CouponSerializer, PaginatedCouponSerializer,
    PaginatedTemplateSerializer, RedemptionRequestSerializer,
    RedemptionSerializer, TemplateSerializer, VerifyRequestSerializer,
    VerifyResponseSerializer,
)
from .pagination import SafePageNumberPagination
from .permissions import HasBranchMembership, IsCustomer, IsStoreStaff
from .recipe_set_serializers import RecipeSetOutputSerializer
from .serializers import ApiErrorSerializer


ERROR_RESPONSES = {
    400: ApiErrorSerializer, 401: ApiErrorSerializer, 403: ApiErrorSerializer,
    404: ApiErrorSerializer, 409: ApiErrorSerializer,
}
PAGE_PARAMETERS = [
    OpenApiParameter('page', int, description='Positive page number.'),
    OpenApiParameter('page_size', int, description='Results per page, maximum 100.'),
]


class PublicCouponTemplateListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id='list_public_coupon_templates', parameters=PAGE_PARAMETERS,
                   responses={200: PaginatedTemplateSerializer, 400: ApiErrorSerializer, 404: ApiErrorSerializer}, auth=[])
    def get(self, request, branch_id):
        get_object_or_404(Branch, pk=branch_id)
        now = timezone.now()
        queryset = CouponTemplate.objects.filter(
            branch_id=branch_id, active=True, valid_from__lte=now, valid_until__gt=now,
        ).prefetch_related('target_products').order_by('id')
        paginator = SafePageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(TemplateSerializer(page, many=True).data)


class MyCouponsView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(operation_id='list_my_coupons',
                   parameters=[*PAGE_PARAMETERS, OpenApiParameter('status', str, enum=['ACQUIRED', 'USED', 'EXPIRED'])],
                   responses={200: PaginatedCouponSerializer, **ERROR_RESPONSES})
    def get(self, request):
        status_filter = request.query_params.get('status')
        if status_filter is not None and status_filter not in {'ACQUIRED', 'USED', 'EXPIRED'}:
            raise ValidationError({'status': ['Expected ACQUIRED, USED or EXPIRED.']})
        now = timezone.now()
        queryset = CustomerCoupon.objects.filter(customer=request.user).order_by('-issued_at', '-id')
        if status_filter == 'USED':
            queryset = queryset.filter(redemption__isnull=False)
        elif status_filter == 'EXPIRED':
            queryset = queryset.filter(redemption__isnull=True, expires_at__lte=now)
        elif status_filter == 'ACQUIRED':
            queryset = queryset.filter(redemption__isnull=True, expires_at__gt=now)
        paginator = SafePageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(CouponSerializer(page, many=True).data)

    @extend_schema(operation_id='issue_recipe_set_coupon', request=CouponIssueRequestSerializer,
                   responses={200: CouponSerializer, 201: CouponSerializer, **ERROR_RESPONSES})
    def post(self, request):
        serializer = CouponIssueRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        coupon, created = issue_recipe_set_coupon(customer=request.user, **serializer.validated_data)
        return Response(CouponSerializer(coupon).data, status=201 if created else 200)


class CouponAcquisitionView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(operation_id='acquire_recipe_set_coupon', request=CouponAcquisitionRequestSerializer,
                   responses={200: CouponAcquisitionResponseSerializer,
                              201: CouponAcquisitionResponseSerializer, **ERROR_RESPONSES})
    def post(self, request):
        serializer = CouponAcquisitionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        coupon, recipe_set, created = acquire_recipe_set_coupon(
            customer=request.user, **serializer.validated_data,
        )
        return Response({
            'coupon': CouponSerializer(coupon).data,
            'recipe_set': RecipeSetOutputSerializer(recipe_set).data,
        }, status=201 if created else 200)


class MyCouponDetailView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(operation_id='retrieve_my_coupon', responses={200: CouponSerializer, **ERROR_RESPONSES})
    def get(self, request, token):
        coupon = get_object_or_404(CustomerCoupon, token=token, customer=request.user)
        return Response(CouponSerializer(coupon).data)


class CashierVerifyView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='verify_cashier_coupon', request=VerifyRequestSerializer,
                   responses={200: VerifyResponseSerializer, **ERROR_RESPONSES})
    def post(self, request, branch_id):
        serializer = VerifyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        coupon = verify_coupon(staff=request.user, token=serializer.validated_data['token'], branch_id=branch_id)
        targets = {target['product_id']: target for target in coupon.eligibility_snapshot['targets']}
        expected_items = []
        for item in coupon.recipe_set.items.select_related('lot').order_by('id'):
            target = targets.get(item.lot.product_id)
            candidates = []
            for lot in visible_lots_for_branch(branch_id).filter(product_id=item.lot.product_id).order_by('id'):
                price = effective_lot_price(lot)
                candidates.append({'lot_id': lot.pk, 'available_quantity': lot.quantity,
                                   'effective_unit_price': str(price.unit_price),
                                   'time_sale_window_id': price.time_sale_window_id})
            expected_items.append({
                'recipe_set_item_id': item.pk, 'product_id': item.lot.product_id,
                'product_name': item.product_name_snapshot, 'selected_quantity': item.quantity,
                'required_quantity': target['required_quantity'] if target else 0,
                'required': bool(target and target['required']),
                'eligible': target is not None,
                'candidate_lots': candidates,
            })
        return Response({
            'coupon': CouponSerializer(coupon).data,
            'verification_status': 'VALID', 'expected_items': expected_items,
        })


class CashierRedemptionView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='redeem_cashier_coupon', request=RedemptionRequestSerializer,
                   responses={200: RedemptionSerializer, 201: RedemptionSerializer, **ERROR_RESPONSES})
    def post(self, request, branch_id, token):
        serializer = RedemptionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        redemption, created = redeem_verified_coupon(
            staff=request.user, branch_id=branch_id, token=token, payload=serializer.validated_data,
        )
        return Response(RedemptionSerializer(redemption).data, status=201 if created else 200)
