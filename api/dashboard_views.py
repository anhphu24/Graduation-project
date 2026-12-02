"""Staff-only store dashboard."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework import serializers
from rest_framework.views import APIView

from stores.dashboard import branch_dashboard
from stores.models import Branch

from .permissions import HasBranchMembership, IsStoreStaff
from .serializers import ApiErrorSerializer


class DashboardSerializer(serializers.Serializer):
    branch_id = serializers.IntegerField()
    food_waste_reduction_kg = serializers.DecimalField(max_digits=18, decimal_places=5)
    co2_reduction_kg = serializers.DecimalField(max_digits=18, decimal_places=6, allow_null=True)
    co2_available = serializers.BooleanField()
    related_sales_revenue_yen = serializers.DecimalField(max_digits=18, decimal_places=2)
    coupon_redemption_count = serializers.IntegerField()


class BranchDashboardView(APIView):
    permission_classes = [IsStoreStaff, HasBranchMembership]

    @extend_schema(operation_id='retrieve_branch_dashboard', responses={
        200: DashboardSerializer, 401: ApiErrorSerializer,
        403: ApiErrorSerializer, 404: ApiErrorSerializer,
    })
    def get(self, request, branch_id):
        branch = get_object_or_404(Branch, pk=branch_id)
        return Response(DashboardSerializer(branch_dashboard(branch)).data)
