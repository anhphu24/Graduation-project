from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from stores.models import Branch, TimeSaleWindow
from stores.permissions import can_manage_branch, has_branch_role
from stores.time_sale_services import create_time_sale, update_time_sale

from .permissions import HasBranchMembership, IsStoreStaff
from .serializers import ApiErrorSerializer
from .time_sale_serializers import TimeSaleOutputSerializer, TimeSalePatchSerializer, TimeSaleWriteSerializer


def _manager_branch(user, branch_id):
    branch = get_object_or_404(Branch, pk=branch_id)
    if not can_manage_branch(user, branch):
        raise NotFound()
    if not has_branch_role(user, branch, {'manager'}):
        raise PermissionDenied('Manager permission is required.')
    return branch


ERRORS = {400: ApiErrorSerializer, 401: ApiErrorSerializer, 403: ApiErrorSerializer,
          404: ApiErrorSerializer, 409: ApiErrorSerializer}


class TimeSaleListView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='list_branch_time_sales', responses={200: TimeSaleOutputSerializer(many=True), **ERRORS})
    def get(self, request, branch_id):
        _manager_branch(request.user, branch_id)
        windows = TimeSaleWindow.objects.filter(branch_id=branch_id).order_by('position', 'id')
        return Response(TimeSaleOutputSerializer(windows, many=True).data)

    @extend_schema(operation_id='create_branch_time_sale', request=TimeSaleWriteSerializer,
                   responses={201: TimeSaleOutputSerializer, **ERRORS})
    def post(self, request, branch_id):
        serializer = TimeSaleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        window = create_time_sale(staff=request.user, branch_id=branch_id, data=serializer.validated_data)
        return Response(TimeSaleOutputSerializer(window).data, status=201)


class TimeSaleDetailView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='update_branch_time_sale', request=TimeSalePatchSerializer,
                   responses={200: TimeSaleOutputSerializer, **ERRORS})
    def patch(self, request, branch_id, window_id):
        serializer = TimeSalePatchSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data:
            raise ValidationError({'non_field_errors': ['Provide at least one field.']})
        window = update_time_sale(staff=request.user, branch_id=branch_id, window_id=window_id,
                                  data=serializer.validated_data)
        return Response(TimeSaleOutputSerializer(window).data)
