import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings

from accounts.models import Profile


User = get_user_model()


class CustomerAccountApiTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.get('/api/v1/auth/csrf')

    def post_registration(self, payload, *, csrf=True):
        headers = {'HTTP_X_CSRFTOKEN': self.client.cookies['csrftoken'].value} if csrf else {}
        return self.client.post('/api/v1/auth/register', json.dumps(payload),
                                content_type='application/json', **headers)

    def test_registration_requires_csrf_and_forces_customer_role(self):
        payload = {'email': 'New@Example.test', 'password': 'valid-password-123-test',
                   'profile': {'family': '田中', 'given': '花子', 'family_kana': 'タナカ'}}
        self.assertEqual(self.post_registration(payload, csrf=False).status_code, 403)
        response = self.post_registration(payload)
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='new@example.test')
        self.assertEqual(user.profile.role, 'customer')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.last_name, '田中')
        self.assertEqual(response.json()['family_kana'], 'タナカ')
        self.assertNotIn('password', response.json())

    def test_registration_rejects_privilege_fields_and_duplicate_email(self):
        payload = {'email': 'one@example.test', 'password': 'valid-password-123-test'}
        self.assertEqual(self.post_registration({**payload, 'is_staff': True}).status_code, 400)
        self.assertEqual(self.post_registration({**payload, 'profile': {'role': 'shop'}}).status_code, 400)
        self.assertEqual(self.post_registration(payload).status_code, 201)
        self.assertEqual(self.post_registration({**payload, 'email': ' ONE@EXAMPLE.TEST '}).status_code, 409)
        self.assertEqual(User.objects.filter(email='one@example.test').count(), 1)

    def test_registration_validates_email_and_password_with_legacy_blank_email(self):
        User.objects.create_user(username='legacy-no-email', email='', password='valid-password-123-test')
        self.assertEqual(self.post_registration({'email': '', 'password': 'valid-password-123-test'}).status_code, 400)
        self.assertEqual(self.post_registration({'email': 'new@example.test', 'password': '123'}).status_code, 400)
        self.assertEqual(self.post_registration({'email': 'new@example.test', 'password': 'valid-password-123-test'}).status_code, 201)
        self.assertEqual(User.objects.get(username='legacy-no-email').email, '')

    def test_registration_requires_complete_valid_input_and_leaves_no_account(self):
        base = {'email': 'invalid-form@example.test', 'password': 'valid-password-123-test'}
        for payload in ({'email': base['email']}, {'password': base['password']},
                        {**base, 'email': 'not-an-email'},
                        {**base, 'password_confirmation': 'different'}):
            with self.subTest(fields=tuple(payload)):
                self.assertEqual(self.post_registration(payload).status_code, 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Profile.objects.exists())

    def test_profile_creation_failure_rolls_back_new_user(self):
        with patch.object(Profile.objects, 'create', side_effect=ValidationError('Invalid profile')):
            response = self.post_registration({'email': 'rollback@example.test',
                                               'password': 'valid-password-123-test'})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email='rollback@example.test').exists())
        self.assertFalse(Profile.objects.exists())

    @override_settings(LOGIN_IP_LIMIT=1)
    def test_registration_is_rate_limited_by_client_ip(self):
        payload = {'email': 'rate@example.test', 'password': 'valid-password-123-test'}
        self.assertEqual(self.post_registration(payload).status_code, 201)
        response = self.post_registration({**payload, 'email': 'second@example.test'})
        self.assertEqual(response.status_code, 429)
        self.assertFalse(User.objects.filter(email='second@example.test').exists())

    def test_profile_requires_customer_and_csrf_for_patch(self):
        self.assertEqual(self.client.get('/api/v1/me/profile').status_code, 401)
        staff = User.objects.create_user(username='staff', password='valid-password-123-test')
        Profile.objects.create(user=staff, role='shop')
        self.client.force_login(staff)
        self.assertEqual(self.client.get('/api/v1/me/profile').status_code, 403)
        self.client.logout()
        user = User.objects.create_user(username='customer@example.test', email='customer@example.test', password='valid-password-123-test')
        Profile.objects.create(user=user, role='customer')
        self.client.force_login(user)
        self.assertEqual(self.client.get('/api/v1/me/profile').status_code, 200)
        self.assertEqual(self.client.patch('/api/v1/me/profile', json.dumps({'given': '花子'}), content_type='application/json').status_code, 403)
        self.client.get('/api/v1/auth/csrf')
        response = self.client.patch('/api/v1/me/profile', json.dumps({'given': '花子'}),
                                     content_type='application/json', HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['given'], '花子')

    def test_profile_address_and_nearby_preference_are_owned_and_validated(self):
        user = User.objects.create_user(username='customer@example.test', email='customer@example.test', password='valid-password-123-test')
        Profile.objects.create(user=user, role='customer')
        self.client.force_login(user)
        self.client.get('/api/v1/auth/csrf')
        headers = {'HTTP_X_CSRFTOKEN': self.client.cookies['csrftoken'].value}
        response = self.client.patch('/api/v1/me/profile', json.dumps({
            'shopping_postal_code': '123-4567', 'shopping_prefecture': '東京都',
            'shopping_city': '新宿区', 'shopping_street': '一丁目 2-3', 'prioritize_nearby': True,
        }), content_type='application/json', **headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['shopping_postal_code'], '123-4567')
        self.assertTrue(response.json()['prioritize_nearby'])
        self.assertEqual(self.client.patch('/api/v1/me/profile', json.dumps({'shopping_postal_code': 'invalid'}),
                                           content_type='application/json', **headers).status_code, 400)
        self.assertEqual(self.client.patch('/api/v1/me/profile', json.dumps({'role': 'shop'}),
                                           content_type='application/json', **headers).status_code, 400)

    def test_profile_email_update_preserves_case_insensitive_uniqueness(self):
        user = User.objects.create_user(username='customer@example.test', email='customer@example.test', password='valid-password-123-test')
        Profile.objects.create(user=user, role='customer')
        other = User.objects.create_user(username='other@example.test', email='other@example.test', password='valid-password-123-test')
        Profile.objects.create(user=other, role='customer')
        self.client.force_login(user)
        self.client.get('/api/v1/auth/csrf')
        headers = {'HTTP_X_CSRFTOKEN': self.client.cookies['csrftoken'].value}
        response = self.client.patch('/api/v1/me/profile', json.dumps({'email': 'OTHER@EXAMPLE.TEST'}),
                                     content_type='application/json', **headers)
        self.assertEqual(response.status_code, 409)
        user.refresh_from_db()
        self.assertEqual(user.email, 'customer@example.test')
