"""Branch administration and coupon campaign management APIs."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.errors import Conflict
from catalog.models import ProductMaster
from coupons.models import CouponTargetProduct, CouponTemplate
from recipes.models import Recipe, RecipeIngredient
from stores.models import Branch, Membership
from stores.permissions import EDITOR, MANAGER, STAFF, has_branch_role

from .management_serializers import (
    BranchSettingsResultSerializer, BranchSettingsSerializer,
    CampaignPageSerializer, CampaignResultSerializer, CampaignWriteSerializer,
    MembershipCreateSerializer, MembershipPageSerializer, MembershipResultSerializer,
)
from .pagination import SafePageNumberPagination
from .serializers import ApiErrorSerializer


User = get_user_model()
ERRORS = {400: ApiErrorSerializer, 401: ApiErrorSerializer, 403: ApiErrorSerializer,
          404: ApiErrorSerializer, 409: ApiErrorSerializer}
PAGE = [OpenApiParameter('page', int), OpenApiParameter('page_size', int)]


def _branch(branch_id):
    return get_object_or_404(Branch.objects.select_related('chain'), pk=branch_id)


def _require_role(user, branch, roles, *, chain=False):
    if not has_branch_role(user, branch, roles, require_chain_scope=chain):
        raise PermissionDenied('この店舗を操作する権限がありません。')


def _validation_error(exc):
    if hasattr(exc, 'message_dict'):
        raise ValidationError(exc.message_dict) from exc
    raise ValidationError(exc.messages) from exc


def _page(request, view, queryset, serializer):
    for name in ('page', 'page_size'):
        value = request.query_params.get(name)
        if value is not None and (not value.isascii() or not value.isdecimal() or int(value) < 1):
            raise ValidationError({name: ['Expected a positive integer.']})
    paginator = SafePageNumberPagination()
    rows = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer(rows, many=True).data)


def _reject_query_params(request, allowed):
    unknown = set(request.query_params) - set(allowed) - {'page', 'page_size'}
    if unknown:
        raise ValidationError({name: ['Unexpected query parameter.'] for name in unknown})


class BranchSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id='update_branch_settings', request=BranchSettingsSerializer,
                   responses={200: BranchSettingsResultSerializer, **ERRORS})
    def patch(self, request, branch_id):
        branch = _branch(branch_id)
        _require_role(request.user, branch, [MANAGER])
        serializer = BranchSettingsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data:
            raise ValidationError({'detail': ['At least one setting is required.']})
        try:
            with transaction.atomic():
                branch = Branch.objects.select_for_update().get(pk=branch.pk)
                for key, value in serializer.validated_data.items():
                    setattr(branch, key, value)
                branch.full_clean()
                branch.save(update_fields=[*serializer.validated_data])
        except DjangoValidationError as exc:
            _validation_error(exc)
        except IntegrityError as exc:
            raise Conflict('店舗の設定が既存のデータと競合します。') from exc
        return Response(BranchSettingsResultSerializer(branch).data)


class BranchMembershipView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id='list_branch_memberships', parameters=PAGE,
                   responses={200: MembershipPageSerializer, **ERRORS})
    def get(self, request, branch_id):
        branch = _branch(branch_id)
        _require_role(request.user, branch, [MANAGER, EDITOR, STAFF])
        _reject_query_params(request, set())
        rows = Membership.objects.filter(
            chain_id=branch.chain_id, active=True,
        ).filter(Q(branch_id=branch.pk) | Q(branch__isnull=True)).order_by('id')
        return _page(request, self, rows, MembershipResultSerializer)

    @extend_schema(operation_id='create_branch_membership', request=MembershipCreateSerializer,
                   responses={201: MembershipResultSerializer, **ERRORS})
    def post(self, request, branch_id):
        branch = _branch(branch_id)
        _require_role(request.user, branch, [MANAGER])
        serializer = MembershipCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data['scope'] == 'chain':
            _require_role(request.user, branch, [MANAGER], chain=True)
        user = get_object_or_404(User.objects.select_related('profile'), pk=data['user_id'], is_active=True)
        if not hasattr(user, 'profile') or user.profile.role != 'shop':
            raise ValidationError({'user_id': ['An active store account is required.']})
        try:
            with transaction.atomic():
                membership = Membership(
                    user=user, chain=branch.chain,
                    branch=branch if data['scope'] == 'branch' else None,
                    permission_role=data['permission_role'], active=True,
                )
                membership.full_clean()
                membership.save()
        except DjangoValidationError as exc:
            if hasattr(exc, 'message_dict') and '__all__' in exc.message_dict:
                raise Conflict('この担当者の所属範囲は既に登録されています。') from exc
            _validation_error(exc)
        except IntegrityError as exc:
            raise Conflict('この担当者の所属範囲は既に登録されています。') from exc
        return Response(MembershipResultSerializer(membership).data, status=201)


def _validate_campaign_relations(branch, recipe_id, *, targets=None):
    if recipe_id is not None and not Recipe.objects.filter(pk=recipe_id).exists():
        raise ValidationError({'recipe_id': ['Recipe does not exist.']})
    if targets is not None:
        ids = {item['product_id'] for item in targets}
        valid = set(ProductMaster.objects.filter(pk__in=ids, chain_id=branch.chain_id).values_list('id', flat=True))
        if ids != valid:
            raise ValidationError({'target_products': ['All products must belong to this store chain.']})
        if recipe_id is not None:
            ingredients = set(RecipeIngredient.objects.filter(
                recipe_id=recipe_id, product_id__in=ids,
            ).values_list('product_id', flat=True))
            if ids != ingredients:
                raise ValidationError({'target_products': ['All targets must be ingredients of the selected recipe.']})


def _save_targets(template, targets):
    CouponTargetProduct.objects.filter(template=template).delete()
    for item in targets:
        CouponTargetProduct.objects.create(template=template, **item)


def _campaign_fields(data, *, creating):
    editable = ('code', 'title', 'terms', 'discount_kind', 'discount_value',
                'valid_from', 'valid_until', 'active', 'recipe_id')
    if creating:
        required = {'code', 'title', 'terms', 'discount_kind', 'discount_value',
                    'valid_from', 'valid_until'}
        missing = required - set(data)
        if missing:
            raise ValidationError({key: ['This field is required.'] for key in missing})
    return {key: data[key] for key in editable if key in data}


def _validate_publication(template, targets):
    if template.active and not targets:
        raise ValidationError({'target_products': ['A published coupon requires configured products.']})
    if template.active and template.valid_until <= timezone.now():
        raise ValidationError({'valid_until': ['A published coupon must have a future expiry.']})
    if template.active and template.recipe_id is not None and not Recipe.objects.filter(
        pk=template.recipe_id, is_customer_approved=True,
    ).exists():
        raise ValidationError({'recipe_id': ['The selected recipe is not approved for customers.']})


class ManagedCampaignListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id='list_managed_coupon_templates',
                   parameters=[*PAGE, OpenApiParameter('active', bool)],
                   responses={200: CampaignPageSerializer, **ERRORS})
    def get(self, request, branch_id):
        branch = _branch(branch_id)
        _require_role(request.user, branch, [MANAGER, EDITOR, STAFF])
        _reject_query_params(request, {'active'})
        active = request.query_params.get('active')
        if active is not None and active.lower() not in {'true', 'false'}:
            raise ValidationError({'active': ['Expected true or false.']})
        rows = CouponTemplate.objects.filter(branch=branch).prefetch_related('target_products').order_by('-id')
        if active is not None:
            rows = rows.filter(active=active.lower() == 'true')
        return _page(request, self, rows, CampaignResultSerializer)


class CampaignListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id='create_coupon_template', request=CampaignWriteSerializer,
                   responses={201: CampaignResultSerializer, **ERRORS})
    def post(self, request, branch_id):
        branch = _branch(branch_id)
        _require_role(request.user, branch, [MANAGER, EDITOR])
        serializer = CampaignWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        values = _campaign_fields(data, creating=True)
        values.setdefault('active', False)
        targets = data.get('target_products', [])
        _validate_campaign_relations(branch, data.get('recipe_id'), targets=targets)
        if CouponTemplate.objects.filter(branch=branch, code=data['code']).exists():
            raise Conflict('同じ店舗にクーポンコードが既に登録されています。')
        try:
            with transaction.atomic():
                campaign = CouponTemplate(branch=branch, **values)
                _validate_publication(campaign, targets)
                if campaign.active:
                    campaign.published_at = timezone.now()
                campaign.save()
                _save_targets(campaign, targets)
        except DjangoValidationError as exc:
            _validation_error(exc)
        except IntegrityError as exc:
            raise Conflict('同じ店舗にクーポンコードが既に登録されています。') from exc
        return Response(CampaignResultSerializer(campaign).data, status=201)


class CampaignDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id='update_coupon_template', request=CampaignWriteSerializer,
                   responses={200: CampaignResultSerializer, **ERRORS})
    def patch(self, request, branch_id, template_id):
        branch = _branch(branch_id)
        _require_role(request.user, branch, [MANAGER, EDITOR])
        serializer = CampaignWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not data:
            raise ValidationError({'detail': ['At least one field is required.']})
        values = _campaign_fields(data, creating=False)
        if 'code' in values and CouponTemplate.objects.filter(
            branch=branch, code=values['code'],
        ).exclude(pk=template_id).exists():
            raise Conflict('同じ店舗にクーポンコードが既に登録されています。')
        try:
            with transaction.atomic():
                campaign = get_object_or_404(CouponTemplate.objects.select_for_update(),
                                             pk=template_id, branch=branch)
                was_active = campaign.active
                for key, value in values.items():
                    setattr(campaign, key, value)
                targets = data.get('target_products')
                if targets is None:
                    targets = list(campaign.target_products.values(
                        'product_id', 'required_quantity', 'required', 'position'))
                _validate_campaign_relations(branch, campaign.recipe_id, targets=targets)
                _validate_publication(campaign, targets)
                if campaign.active and not was_active and campaign.published_at is None:
                    campaign.published_at = timezone.now()
                campaign.save()
                if 'target_products' in data:
                    _save_targets(campaign, targets)
        except DjangoValidationError as exc:
            _validation_error(exc)
        except IntegrityError as exc:
            raise Conflict('更新内容が既存のキャンペーンと競合します。') from exc
        return Response(CampaignResultSerializer(campaign).data)
