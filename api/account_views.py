from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import serializers as drf_serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.services import (
    consume_login_attempt, create_customer_account, trusted_client_ip,
    update_customer_profile,
)
from api.errors import Conflict
from api.permissions import IsCustomer
from .account_serializers import CustomerProfileSerializer, RegistrationSerializer


def profile_payload(user):
    profile = user.profile
    return {
        'id': user.pk, 'family': user.last_name, 'given': user.first_name,
        'family_kana': profile.family_kana, 'given_kana': profile.given_kana,
        'email': user.email, 'gender': profile.gender, 'role': profile.role,
        'shopping_postal_code': profile.shopping_postal_code,
        'shopping_prefecture': profile.shopping_prefecture,
        'shopping_city': profile.shopping_city,
        'shopping_street': profile.shopping_street,
        'prioritize_nearby': profile.prioritize_nearby,
    }


def raise_api_validation(exc):
    if hasattr(exc, 'message_dict'):
        details = exc.message_dict
        if 'email' in details and any('既に使用' in str(item) for item in details['email']):
            raise Conflict('このメールアドレスは既に使用されています。') from exc
        raise drf_serializers.ValidationError(details) from exc
    raise drf_serializers.ValidationError(exc.messages) from exc


@method_decorator(csrf_protect, name='dispatch')
class CustomerRegistrationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(request=RegistrationSerializer, responses={201: CustomerProfileSerializer}, auth=[])
    def post(self, request):
        if not consume_login_attempt(
            kind='registration-ip', identifier=trusted_client_ip(request),
            limit=settings.LOGIN_IP_LIMIT,
            window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW,
        ):
            return Response({'error': {'code': 'THROTTLED', 'message': 'Too many registration attempts.'}},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                user = create_customer_account(email=data['email'], password=data['password'])
                names = data.get('profile', {})
                user.last_name = names.get('family', '')
                user.first_name = names.get('given', '')
                user.save(update_fields=['last_name', 'first_name'])
                user.profile.family_kana = names.get('family_kana', '')
                user.profile.given_kana = names.get('given_kana', '')
                user.profile.save(update_fields=['family_kana', 'given_kana'])
        except DjangoValidationError as exc:
            raise_api_validation(exc)
        except IntegrityError as exc:
            raise Conflict('このメールアドレスは既に使用されています。') from exc
        return Response(profile_payload(user), status=status.HTTP_201_CREATED)


class CustomerProfileView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(responses={200: CustomerProfileSerializer})
    def get(self, request):
        return Response(profile_payload(request.user))

    @extend_schema(request=CustomerProfileSerializer, responses={200: CustomerProfileSerializer})
    def patch(self, request):
        serializer = CustomerProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        current = profile_payload(request.user)
        address_fields = (
            'shopping_postal_code', 'shopping_prefecture', 'shopping_city',
            'shopping_street', 'prioritize_nearby',
        )
        try:
            with transaction.atomic():
                user = update_customer_profile(
                    user=request.user,
                    family=data.get('family', current['family']),
                    given=data.get('given', current['given']),
                    family_kana=data.get('family_kana', current['family_kana']),
                    given_kana=data.get('given_kana', current['given_kana']),
                    email=data.get('email', current['email']),
                )
                updated = [field for field in address_fields if field in data]
                for field in updated:
                    setattr(user.profile, field, data[field])
                if updated:
                    user.profile.save(update_fields=updated)
        except DjangoValidationError as exc:
            raise_api_validation(exc)
        except IntegrityError as exc:
            raise Conflict('更新内容が既存のデータと競合します。') from exc
        return Response(profile_payload(user))
