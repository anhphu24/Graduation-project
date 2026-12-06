from rest_framework.exceptions import APIException, AuthenticationFailed, NotAuthenticated
from rest_framework.views import exception_handler
from rest_framework.response import Response


class Conflict(APIException):
    status_code = 409
    default_detail = 'The requested operation conflicts with the current state.'
    default_code = 'conflict'


class ServiceUnavailable(APIException):
    status_code = 503
    default_detail = 'The external service is unavailable.'
    default_code = 'service_unavailable'


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return Response({'error': {'code': 'INTERNAL_ERROR', 'message': 'Internal server error.'}}, status=500)
    if isinstance(exc, (AuthenticationFailed, NotAuthenticated)):
        response.status_code = 401
    detail = response.data
    if isinstance(detail, dict) and 'detail' in detail:
        message = str(detail['detail'])
        fields = None
    else:
        message = 'Invalid request.'
        fields = detail
    response.data = {'error': {
        'code': getattr(exc, 'default_code', 'error').upper(),
        'message': message,
        **({'fields': fields} if fields is not None else {}),
    }}
    return response

def csrf_failure(request, reason=''):
    from django.http import JsonResponse
    from django.views.csrf import csrf_failure as default_failure
    if request.path.startswith('/api/'):
        return JsonResponse({'error': {'code': 'CSRF_FAILED', 'message': 'CSRF validation failed.'}}, status=403)
    return default_failure(request, reason=reason)
