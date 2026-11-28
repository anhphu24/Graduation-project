from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.services import consume_login_attempt, refund_login_attempt, trusted_client_ip
from stores.permissions import branches_for_user
from .serializers import LoginRequestSerializer, SessionSerializer

def session_payload(user):
    profile = getattr(user, 'profile', None)
    return {'user': {'id': user.pk, 'username': user.username, 'email': user.email},
            'profile': None if profile is None else {'role': profile.role, 'family_kana': profile.family_kana, 'given_kana': profile.given_kana},
            'branches': list(branches_for_user(user).values('id', 'chain_id', 'name', 'address'))}

@method_decorator(ensure_csrf_cookie, name='dispatch')
class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={204: None}, auth=[])
    def get(self, request):
        get_token(request)
        return Response(status=status.HTTP_204_NO_CONTENT)

@method_decorator(csrf_protect, name='dispatch')
class LoginView(APIView):
    authentication_classes = []  # Explicit csrf_protect covers anonymous login.
    permission_classes = [AllowAny]

    @extend_schema(request=LoginRequestSerializer, responses={200: SessionSerializer}, auth=[])
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data['identifier']
        client_ip = trusted_client_ip(request)
        allowed_ip = consume_login_attempt(kind='ip', identifier=client_ip, limit=settings.LOGIN_IP_LIMIT, window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW)
        allowed_account = consume_login_attempt(kind='account', identifier=identifier, limit=settings.LOGIN_ACCOUNT_LIMIT, window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW)
        if not (allowed_ip and allowed_account):
            return Response({'error': {'code': 'THROTTLED', 'message': 'Too many login attempts.'}}, status=429)
        user = authenticate(request, username=identifier, password=serializer.validated_data['password'])
        if user is None or not user.is_active:
            return Response({'error': {'code': 'INVALID_CREDENTIALS', 'message': 'Invalid credentials.'}}, status=401)
        login(request, user)
        refund_login_attempt(kind='ip', identifier=client_ip)
        refund_login_attempt(kind='account', identifier=identifier)
        return Response(session_payload(user))

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=204)

class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: SessionSerializer})
    def get(self, request):
        return Response(session_payload(request.user))
