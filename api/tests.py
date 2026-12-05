from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from rest_framework.test import APIRequestFactory
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from accounts.models import Profile
from stores.models import Branch, Chain, Membership
from api.permissions import HasBranchMembership, IsAdministrator, IsCustomer, IsStoreStaff

User = get_user_model()

class AuthFoundationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='customer@example.test', email='customer@example.test', password='valid-test-password-123')
        Profile.objects.create(user=self.user, role='customer')
        self.client = Client(enforce_csrf_checks=True)

    def test_csrf_login_session_me_and_logout(self):
        self.assertEqual(self.client.post('/api/v1/auth/login', data='{"identifier":"customer@example.test","password":"valid-test-password-123"}', content_type='application/json').status_code, 403)
        csrf_response = self.client.get('/api/v1/auth/csrf')
        self.assertEqual(csrf_response.status_code, 204)
        token = csrf_response.cookies['csrftoken'].value
        response = self.client.post('/api/v1/auth/login', data='{"identifier":"customer@example.test","password":"valid-test-password-123"}', content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['id'], self.user.pk)
        self.assertEqual(self.client.get('/api/v1/auth/me').status_code, 200)
        new_token = self.client.cookies['csrftoken'].value
        self.assertEqual(self.client.post('/api/v1/auth/logout', HTTP_X_CSRFTOKEN=new_token).status_code, 204)
        self.assertEqual(self.client.get('/api/v1/auth/me').status_code, 401)

    def test_invalid_credentials_do_not_authenticate(self):
        self.client.get('/api/v1/auth/csrf')
        token = self.client.cookies['csrftoken'].value
        response = self.client.post('/api/v1/auth/login', data='{"identifier":"customer@example.test","password":"wrong"}', content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error']['code'], 'INVALID_CREDENTIALS')
        self.assertEqual(self.client.get('/api/v1/auth/me').status_code, 401)

    def test_login_rejects_privileged_fields(self):
        self.client.get('/api/v1/auth/csrf')
        response = self.client.post('/api/v1/auth/login', data='{"identifier":"customer@example.test","password":"valid-test-password-123","is_staff":true}', content_type='application/json', HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.client.get('/api/v1/auth/me').status_code == 200)

    def test_branch_permissions_do_not_trust_parameters(self):
        staff = User.objects.create_user(username='staff@example.test', password='valid-test-password-123')
        chain = Chain.objects.create(name='Chain A')
        own = Branch.objects.create(chain=chain, name='Own', address='Tokyo', store_code='TEST-OWN', partner_type='test')
        other = Branch.objects.create(chain=chain, name='Other', address='Osaka', store_code='TEST-OTHER', partner_type='test')
        Membership.objects.create(user=staff, chain=chain, branch=own, permission_role='staff')
        req = type('Request', (), {'user': staff})()
        view = type('View', (), {'kwargs': {'branch_id': own.pk}})()
        self.assertTrue(HasBranchMembership().has_permission(req, view))
        view.kwargs['branch_id'] = other.pk
        self.assertFalse(HasBranchMembership().has_permission(req, view))
        self.assertTrue(IsStoreStaff().has_permission(req, view))
        self.assertFalse(IsAdministrator().has_permission(req, view))
        self.assertTrue(IsCustomer().has_permission(type('Request', (), {'user': self.user})(), view))

    def test_unexpected_api_error_is_sanitized_json(self):
        class BrokenView(APIView):
            authentication_classes = []
            permission_classes = [AllowAny]

            def get(self, request):
                raise RuntimeError('PRIVATE_MARKER_should_not_escape')

        request = APIRequestFactory().get('/api/v1/broken')
        response = BrokenView.as_view()(request)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data, {'error': {'code': 'INTERNAL_ERROR', 'message': 'Internal server error.'}})
        self.assertNotIn('PRIVATE_MARKER', str(response.data))

    def test_schema_and_docs_expose_phase30b_domain_routes(self):
        self.assertEqual(self.client.get('/api/schema/').status_code, 302)
        admin_user = User.objects.create_superuser(username='admin@example.test', email='admin@example.test', password='valid-test-password-123')
        self.client.force_login(admin_user)
        schema = self.client.get('/api/schema/')
        self.assertEqual(schema.status_code, 200)
        self.assertIn(b'/api/v1/auth/login', schema.content)
        self.assertIn(b'/api/v1/me/coupons', schema.content)
        self.assertIn(b'/api/v1/me/recipe-sets', schema.content)
        self.assertEqual(self.client.get('/api/docs/').status_code, 200)
