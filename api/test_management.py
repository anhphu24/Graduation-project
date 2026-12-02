"""Role and campaign checks on the isolated PostgreSQL test database."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Profile
from catalog.models import ProductMaster
from coupons.models import CouponTargetProduct, CouponTemplate, CustomerCoupon
from recipes.models import Recipe, RecipeIngredient
from stores.models import Branch, Chain, Membership


User = get_user_model()


class ManagementApiTests(TestCase):
    def setUp(self):
        self.chain = Chain.objects.create(name='Chain One')
        self.other_chain = Chain.objects.create(name='Chain Two')
        self.branch = Branch.objects.create(chain=self.chain, name='Main', address='Tokyo',
                                            store_code='B-MAIN', partner_type='supermarket')
        self.other_branch = Branch.objects.create(chain=self.chain, name='Side', address='Chiba',
                                                  store_code='B-SIDE', partner_type='supermarket')
        self.foreign_branch = Branch.objects.create(chain=self.other_chain, name='Outside', address='Osaka',
                                                    store_code='B-FOREIGN', partner_type='supermarket')
        self.manager = self.staff_user('manager', self.branch, 'manager')
        self.chain_manager = self.staff_user('chain-manager', None, 'manager')
        self.editor = self.staff_user('editor', self.branch, 'editor')
        self.staff = self.staff_user('staff', self.branch, 'staff')
        self.legacy = self.staff_user('legacy', self.branch, None)
        self.customer = User.objects.create_user(username='customer', password='valid-password-123')
        Profile.objects.create(user=self.customer, role='customer')
        self.product = ProductMaster.objects.create(chain=self.chain, name='Tomato', stock_unit='piece',
                                                    jan='4901234567894')
        self.foreign_product = ProductMaster.objects.create(chain=self.other_chain, name='Elsewhere',
                                                            stock_unit='piece', jan='4901234567894')
        self.manager_url = f'/api/v1/branches/{self.branch.pk}'
        self.memberships_url = f'{self.manager_url}/memberships'
        self.campaign_url = f'{self.manager_url}/coupon-templates'

    def staff_user(self, name, branch, role):
        user = User.objects.create_user(username=name, password='valid-password-123')
        Profile.objects.create(user=user, role='shop')
        Membership.objects.create(user=user, chain=self.chain, branch=branch,
                                  permission_role=role or 'legacy')
        if role is None:
            Membership.objects.filter(user=user).update(permission_role=None)
        return user

    def as_user(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def campaign_payload(self, *, active=False, product_id=None):
        now = timezone.now()
        return {
            'code': 'SAVE20', 'title': '野菜セット割引', 'terms': '対象食材をレジで確認',
            'discount_kind': 'percent', 'discount_value': '20.00',
            'valid_from': (now - timedelta(hours=1)).isoformat(),
            'valid_until': (now + timedelta(days=2)).isoformat(),
            'active': active,
            'target_products': [{
                'product_id': product_id or self.product.pk, 'required_quantity': 2,
                'required': True, 'position': 1,
            }],
        }

    def test_branch_settings_manager_only_and_scope(self):
        self.assertEqual(self.as_user(self.editor).patch(self.manager_url, {'name': 'Wrong'}, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.staff).patch(self.manager_url, {'name': 'Wrong'}, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.legacy).patch(self.manager_url, {'name': 'Wrong'}, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.manager).patch(f'/api/v1/branches/{self.other_branch.pk}', {'name': 'Wrong'}, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.manager).patch(f'/api/v1/branches/{self.foreign_branch.pk}', {'name': 'Wrong'}, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.manager).patch(self.manager_url, {'name': ''}, format='json').status_code, 400)
        response = self.as_user(self.manager).patch(self.manager_url, {'name': 'Updated'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.branch.refresh_from_db()
        self.assertEqual(self.branch.name, 'Updated')
        self.assertEqual(self.as_user(self.chain_manager).patch(f'/api/v1/branches/{self.other_branch.pk}', {'address': 'New'}, format='json').status_code, 200)

    def test_membership_read_is_scoped_and_omits_email(self):
        response = self.as_user(self.staff).get(self.memberships_url)
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data['count'], 4)
        self.assertNotIn('email', str(response.data))
        self.assertEqual(self.as_user(self.legacy).get(self.memberships_url).status_code, 403)
        self.assertEqual(self.as_user(self.staff).get(f'/api/v1/branches/{self.other_branch.pk}/memberships').status_code, 403)
        self.assertEqual(self.as_user(self.staff).get(f'/api/v1/branches/{self.foreign_branch.pk}/memberships').status_code, 403)

    def test_membership_create_scope_role_and_privilege_guards(self):
        candidate = User.objects.create_user(username='candidate', password='valid-password-123')
        Profile.objects.create(user=candidate, role='shop')
        body = {'user_id': candidate.pk, 'scope': 'branch', 'permission_role': 'editor'}
        self.assertEqual(self.as_user(self.editor).post(self.memberships_url, body, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.legacy).post(self.memberships_url, body, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.manager).post(self.memberships_url, {**body, 'scope': 'chain'}, format='json').status_code, 403)
        self.assertEqual(self.as_user(self.manager).post(self.memberships_url, {**body, 'permission_role': 'superuser'}, format='json').status_code, 400)
        response = self.as_user(self.manager).post(self.memberships_url, body, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['branch_id'], self.branch.pk)
        self.assertEqual(self.as_user(self.manager).post(self.memberships_url, body, format='json').status_code, 409)
        chain_candidate = User.objects.create_user(username='chain-candidate', password='valid-password-123')
        Profile.objects.create(user=chain_candidate, role='shop')
        chain_body = {'user_id': chain_candidate.pk, 'scope': 'chain', 'permission_role': 'manager'}
        response = self.as_user(self.chain_manager).post(self.memberships_url, chain_body, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.data['branch_id'])
        self.assertEqual(self.as_user(self.manager).post(self.memberships_url, {**body, 'user_id': self.customer.pk}, format='json').status_code, 400)

    def test_campaign_create_draft_publish_and_public_visibility(self):
        response = self.as_user(self.editor).post(self.campaign_url, self.campaign_payload(), format='json')
        self.assertEqual(response.status_code, 201)
        template_id = response.data['id']
        self.assertFalse(response.data['active'])
        self.assertIsNone(response.data['published_at'])
        self.assertEqual(CouponTargetProduct.objects.filter(template_id=template_id).count(), 1)
        public = APIClient().get(self.campaign_url)
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.data['count'], 0)
        published = self.as_user(self.editor).patch(f'{self.campaign_url}/{template_id}', {'active': True}, format='json')
        self.assertEqual(published.status_code, 200)
        self.assertIsNotNone(published.data['published_at'])
        self.assertEqual(APIClient().get(self.campaign_url).data['count'], 1)
        self.assertEqual(self.as_user(self.staff).patch(f'{self.campaign_url}/{template_id}', {'active': False}, format='json').status_code, 403)

    def test_campaign_validation_ownership_and_management_list(self):
        self.assertEqual(self.as_user(self.staff).post(self.campaign_url, self.campaign_payload(), format='json').status_code, 403)
        self.assertEqual(self.as_user(self.legacy).post(self.campaign_url, self.campaign_payload(), format='json').status_code, 403)
        self.assertEqual(self.as_user(self.editor).post(self.campaign_url, self.campaign_payload(product_id=self.foreign_product.pk), format='json').status_code, 400)
        invalid = self.campaign_payload()
        invalid['discount_value'] = '101.00'
        self.assertEqual(self.as_user(self.editor).post(self.campaign_url, invalid, format='json').status_code, 400)
        self.assertEqual(self.as_user(self.editor).post(self.campaign_url, self.campaign_payload(), format='json').status_code, 201)
        self.assertEqual(self.as_user(self.editor).post(self.campaign_url, self.campaign_payload(), format='json').status_code, 409)
        manage_url = f'{self.campaign_url}/manage'
        self.assertEqual(self.as_user(self.staff).get(manage_url).data['count'], 1)
        self.assertEqual(self.as_user(self.legacy).get(manage_url).status_code, 403)
        self.assertEqual(self.as_user(self.staff).get(manage_url + '?active=invalid').status_code, 400)
        self.assertEqual(self.as_user(self.staff).get(f'/api/v1/branches/{self.other_branch.pk}/coupon-templates/manage').status_code, 403)

    def test_campaign_recipe_targets_must_match_and_cross_branch_write_is_denied(self):
        recipe = Recipe.objects.create(title='Soup', instructions='Cook', source='editorial')
        payload = {**self.campaign_payload(), 'recipe_id': recipe.pk}
        self.assertEqual(self.as_user(self.editor).post(self.campaign_url, payload, format='json').status_code, 400)
        RecipeIngredient.objects.create(recipe=recipe, product=self.product, ingredient_role='main')
        created = self.as_user(self.editor).post(self.campaign_url, payload, format='json')
        self.assertEqual(created.status_code, 201)
        detail = f'{self.campaign_url}/{created.data["id"]}'
        self.assertEqual(self.as_user(self.editor).patch(detail, {'active': True}, format='json').status_code, 400)
        recipe.is_customer_approved = True
        recipe.save(update_fields=['is_customer_approved'])
        self.assertEqual(self.as_user(self.editor).patch(detail, {'active': True}, format='json').status_code, 200)
        other_url = f'/api/v1/branches/{self.other_branch.pk}/coupon-templates'
        self.assertEqual(self.as_user(self.editor).post(other_url, {**payload, 'code': 'OTHER'}, format='json').status_code, 403)
        foreign_url = f'/api/v1/branches/{self.foreign_branch.pk}/coupon-templates'
        self.assertEqual(self.as_user(self.editor).post(foreign_url, {**payload, 'code': 'FOREIGN'}, format='json').status_code, 403)

    def test_campaign_patch_does_not_change_issued_snapshot(self):
        response = self.as_user(self.manager).post(self.campaign_url, self.campaign_payload(active=True), format='json')
        self.assertEqual(response.status_code, 201)
        template = CouponTemplate.objects.get(pk=response.data['id'])
        old_value = template.discount_value
        self.assertEqual(old_value, Decimal('20.00'))
        issued = CustomerCoupon.objects.create(
            template=template, customer=self.customer, branch=self.branch,
            chain_name=self.chain.name, branch_name=self.branch.name,
            title=template.title, terms=template.terms,
            discount_kind=template.discount_kind, discount_value=template.discount_value,
            issued_at=timezone.now(), expires_at=template.valid_until,
        )
        patched = self.as_user(self.manager).patch(f'{self.campaign_url}/{template.pk}', {
            'discount_value': '10.00', 'active': False,
        }, format='json')
        self.assertEqual(patched.status_code, 200)
        self.assertFalse(patched.data['active'])
        self.assertEqual(CouponTargetProduct.objects.filter(template=template).count(), 1)
        issued.refresh_from_db()
        self.assertEqual(issued.discount_value, old_value)

    def test_csrf_on_management_writes(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.manager)
        self.assertEqual(client.patch(self.manager_url, data='{"name":"No CSRF"}', content_type='application/json').status_code, 403)
        self.assertEqual(client.post(self.memberships_url, data='{"user_id":1,"scope":"branch","permission_role":"staff"}', content_type='application/json').status_code, 403)
        self.assertEqual(client.post(self.campaign_url, data='{}', content_type='application/json').status_code, 403)
