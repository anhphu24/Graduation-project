"""Store, product and inventory API checks on isolated PostgreSQL tests."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from catalog.models import ProductImage, ProductMaster, StoreLot
from stores.models import Branch, Chain, Membership

from .store_catalog_views import (
    PublicBranchDetailView, PublicBranchListView, PublicLotDetailView,
    PublicLotListView, StaffLotDetailView, StaffLotListView,
    StaffProductListView,
)


class StoreCatalogApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        users = get_user_model()
        self.manager = users.objects.create_user(username='catalog-manager')
        self.editor = users.objects.create_user(username='catalog-editor')
        self.staff = users.objects.create_user(username='catalog-staff')
        self.legacy = users.objects.create_user(username='catalog-legacy')
        self.outsider = users.objects.create_user(username='catalog-outsider')
        self.chain = Chain.objects.create(name='Catalog chain')
        self.other_chain = Chain.objects.create(name='Other catalog chain')
        self.branch = Branch.objects.create(chain=self.chain, name='Central', address='Tokyo',
                                            store_code='CAT-CENTRAL', partner_type='supermarket')
        self.other_branch = Branch.objects.create(chain=self.chain, name='West', address='Osaka',
                                                  store_code='CAT-WEST', partner_type='supermarket')
        self.foreign_branch = Branch.objects.create(chain=self.other_chain, name='Foreign', address='Kyoto',
                                                    store_code='CAT-FOREIGN', partner_type='supermarket')
        Membership.objects.create(user=self.manager, chain=self.chain, branch=None, permission_role='manager')
        Membership.objects.create(user=self.editor, chain=self.chain, branch=self.branch, permission_role='editor')
        Membership.objects.create(user=self.staff, chain=self.chain, branch=self.branch, permission_role='staff')
        Membership.objects.create(user=self.legacy, chain=self.chain, branch=self.branch, permission_role='staff')
        Membership.objects.filter(user=self.legacy).update(permission_role=None)
        Membership.objects.create(user=self.outsider, chain=self.other_chain, branch=self.foreign_branch,
                                  permission_role='manager')
        self.product = ProductMaster.objects.create(chain=self.chain, name='トマト', jan='4901234567894',
                                                    stock_unit='個', category='野菜')
        ProductImage.objects.create(product=self.product, storage_key='private/media/tomato.jpg',
                                    content_type='image/jpeg', alt_text='トマトの写真')
        self.foreign_product = ProductMaster.objects.create(chain=self.other_chain, name='他社商品',
                                                            jan='4901234567894', stock_unit='個')
        self.lot = self.make_lot('LOT-1', quantity=5)
        self.inactive_lot = self.make_lot('LOT-INACTIVE', quantity=5, active=False)
        self.empty_lot = self.make_lot('LOT-EMPTY', quantity=0)
        self.expired_lot = self.make_lot('LOT-EXPIRED', quantity=5,
                                         expiry_date=timezone.localdate() - timedelta(days=1))

    def make_lot(self, code, *, quantity, active=True, expiry_date=None):
        return StoreLot.objects.create(
            branch=self.branch, product=self.product, lot_code=code, quantity=quantity,
            regular_price=Decimal('250.00'), sale_price=Decimal('180.00'),
            expiry_date=expiry_date or timezone.localdate() + timedelta(days=1),
            date_kind=StoreLot.DateKind.BEST_BEFORE, active=active,
        )

    def call(self, view, method, path, *, user=None, data=None, kwargs=None):
        request = getattr(self.factory, method)(path, data or {}, format='json')
        if user is not None:
            force_authenticate(request, user=user)
        return view.as_view()(request, **(kwargs or {}))

    def lot_payload(self, **changes):
        data = {
            'product_id': self.product.pk, 'lot_code': 'NEW-LOT', 'quantity': 4,
            'regular_price': '250.00', 'sale_price': '180.00',
            'expiry_date': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'date_kind': 'best_before',
        }
        data.update(changes)
        return data

    def test_public_branches_are_searchable(self):
        response = self.call(PublicBranchListView, 'get', '/api/v1/branches?search=Central')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        detail = self.call(PublicBranchDetailView, 'get', '/api/v1/branches/1',
                           kwargs={'branch_id': self.branch.pk})
        self.assertEqual(detail.data['name'], 'Central')
        self.assertEqual(self.call(PublicBranchListView, 'get',
                                   '/api/v1/branches?search=' + 'x' * 101).status_code, 400)

    def test_registered_routes_serve_public_and_staff_requests(self):
        client = APIClient()
        self.assertEqual(client.get('/api/v1/branches').status_code, 200)
        self.assertEqual(client.get(f'/api/v1/branches/{self.branch.pk}').status_code, 200)
        self.assertEqual(client.get(f'/api/v1/branches/{self.branch.pk}/lots').status_code, 200)
        self.assertEqual(client.get(f'/api/v1/branches/{self.branch.pk}/lots/{self.lot.pk}').status_code, 200)
        client.force_authenticate(user=self.staff)
        self.assertEqual(client.get(f'/api/v1/branches/{self.branch.pk}/inventory/lots').status_code, 200)
        self.assertEqual(client.get(f'/api/v1/branches/{self.branch.pk}/inventory/lots/{self.lot.pk}').status_code, 200)
        self.assertEqual(client.get(f'/api/v1/branches/{self.branch.pk}/products').status_code, 200)

    def test_public_lots_hide_internal_codes_counts_and_unavailable_rows(self):
        response = self.call(PublicLotListView, 'get', '/api/v1/branches/1/lots',
                             kwargs={'branch_id': self.branch.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        shown = response.data['results'][0]
        self.assertEqual(shown['availability'], 'CURRENTLY_LISTED')
        self.assertNotIn('quantity', shown)
        self.assertNotIn('lot_code', shown)
        self.assertNotIn('storage_key', str(shown))
        self.assertIn('alt_text', shown['product']['images'][0])
        self.assertEqual(self.call(PublicLotDetailView, 'get', '/x', kwargs={
            'branch_id': self.branch.pk, 'lot_id': self.expired_lot.pk,
        }).status_code, 404)
        self.assertEqual(self.call(PublicLotDetailView, 'get', '/x', kwargs={
            'branch_id': self.branch.pk, 'lot_id': self.lot.pk,
        }).status_code, 200)

    def test_public_lot_exposes_recorded_origin_without_inventing_one(self):
        path = f'/api/v1/branches/{self.branch.pk}/lots'
        kwargs = {'branch_id': self.branch.pk}
        self.assertIsNone(self.call(PublicLotListView, 'get', path, kwargs=kwargs)
                          .data['results'][0]['product']['origin'])
        self.product.origin = '茨城県'
        self.product.save(update_fields=['origin'])
        response = self.call(PublicLotDetailView, 'get', f'{path}/{self.lot.pk}',
                             kwargs={**kwargs, 'lot_id': self.lot.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['product']['origin'], '茨城県')
        staff_response = self.call(StaffLotListView, 'get',
                                   f'/api/v1/branches/{self.branch.pk}/inventory/lots',
                                   user=self.staff, kwargs=kwargs)
        self.assertEqual(staff_response.status_code, 200)
        self.assertEqual(staff_response.data['results'][0]['product']['origin'], '茨城県')

    def test_public_lot_search_and_category_do_not_override_visibility(self):
        url = f'/api/v1/branches/{self.branch.pk}/lots?q=トマト&category=野菜'
        self.assertEqual(self.call(PublicLotListView, 'get', url,
                                   kwargs={'branch_id': self.branch.pk}).data['count'], 1)
        self.assertEqual(self.call(PublicLotListView, 'get', url + '&active=false',
                                   kwargs={'branch_id': self.branch.pk}).status_code, 400)

    def test_staff_reads_are_branch_and_chain_scoped(self):
        response = self.call(StaffLotListView, 'get', '/x?active=false', user=self.staff,
                             kwargs={'branch_id': self.branch.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['lot_code'], 'LOT-INACTIVE')
        self.assertEqual(response.data['results'][0]['product']['name'], 'トマト')
        self.assertEqual(self.call(StaffLotListView, 'get', '/x', user=self.staff,
                                   kwargs={'branch_id': self.other_branch.pk}).status_code, 403)
        self.assertEqual(self.call(StaffLotDetailView, 'get', '/x', user=self.staff,
                                   kwargs={'branch_id': self.branch.pk, 'lot_id': self.lot.pk}).status_code, 200)
        self.assertEqual(self.call(StaffLotDetailView, 'get', '/x', user=self.staff,
                                   kwargs={'branch_id': self.branch.pk, 'lot_id': self.lot.pk + 999}).status_code, 404)
        products = self.call(StaffProductListView, 'get', '/x?jan=4901234567894', user=self.staff,
                             kwargs={'branch_id': self.branch.pk})
        self.assertEqual(products.status_code, 200)
        self.assertEqual(products.data['count'], 1)
        self.assertEqual(products.data['results'][0]['id'], self.product.pk)
        self.assertNotIn('storage_key', str(products.data))
        self.assertEqual(self.call(StaffProductListView, 'get', '/x?jan=bad', user=self.staff,
                                   kwargs={'branch_id': self.branch.pk}).status_code, 400)

    def test_product_create_requires_chain_editor_and_valid_unique_jan(self):
        path = f'/api/v1/branches/{self.branch.pk}/products'
        payload = {'name': '豆腐', 'jan': '12345670', 'storage': 'chilled', 'stock_unit': '丁'}
        kwargs = {'branch_id': self.branch.pk}
        self.assertEqual(self.call(StaffProductListView, 'post', path, user=self.staff,
                                   data=payload, kwargs=kwargs).status_code, 403)
        self.assertEqual(self.call(StaffProductListView, 'post', path, user=self.editor,
                                   data=payload, kwargs=kwargs).status_code, 403)
        self.assertEqual(self.call(StaffProductListView, 'post', path, user=self.legacy,
                                   data=payload, kwargs=kwargs).status_code, 403)
        self.assertEqual(self.call(StaffProductListView, 'post', path, user=self.manager,
                                   data={**payload, 'jan': ''}, kwargs=kwargs).status_code, 400)
        response = self.call(StaffProductListView, 'post', path, user=self.manager,
                             data=payload, kwargs=kwargs)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ProductMaster.objects.get(pk=response.data['id']).chain_id, self.chain.pk)
        self.assertEqual(self.call(StaffProductListView, 'post', path, user=self.manager,
                                   data=payload, kwargs=kwargs).status_code, 409)

    def test_inventory_write_requires_editor_and_preserves_lot_identity(self):
        path = f'/api/v1/branches/{self.branch.pk}/inventory/lots'
        kwargs = {'branch_id': self.branch.pk}
        self.assertEqual(self.call(StaffLotListView, 'post', path, user=self.staff,
                                   data=self.lot_payload(), kwargs=kwargs).status_code, 403)
        self.assertEqual(self.call(StaffLotListView, 'post', path, user=self.legacy,
                                   data=self.lot_payload(), kwargs=kwargs).status_code, 403)
        Membership.objects.filter(user=self.editor).update(active=False)
        self.assertEqual(self.call(StaffLotListView, 'post', path, user=self.editor,
                                   data=self.lot_payload(), kwargs=kwargs).status_code, 403)
        Membership.objects.filter(user=self.editor).update(active=True)
        response = self.call(StaffLotListView, 'post', path, user=self.editor,
                             data=self.lot_payload(), kwargs=kwargs)
        self.assertEqual(response.status_code, 201)
        lot_id = response.data['id']
        self.assertEqual(self.call(StaffLotListView, 'post', path, user=self.editor,
                                   data=self.lot_payload(), kwargs=kwargs).status_code, 409)
        update = self.call(StaffLotDetailView, 'patch', path + f'/{lot_id}', user=self.editor,
                           data={'quantity': 2, 'sale_price': '160.00'},
                           kwargs={**kwargs, 'lot_id': lot_id})
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.data['quantity'], 2)
        self.assertEqual(update.data['product_id'], self.product.pk)
        self.assertEqual(self.call(StaffLotDetailView, 'patch', '/x', user=self.editor,
                                   data={'product_id': self.foreign_product.pk},
                                   kwargs={**kwargs, 'lot_id': lot_id}).status_code, 400)

    def test_invalid_product_lot_price_expiry_and_branch_fail_without_partial_write(self):
        kwargs = {'branch_id': self.branch.pk}
        path = f'/api/v1/branches/{self.branch.pk}/inventory/lots'
        invalid = [
            self.lot_payload(product_id=self.foreign_product.pk),
            self.lot_payload(sale_price='300.00'),
            self.lot_payload(quantity=-1),
            self.lot_payload(expiry_date=(timezone.localdate() - timedelta(days=1)).isoformat()),
        ]
        expected = [404, 400, 400, 400]
        for payload, status in zip(invalid, expected):
            self.assertEqual(self.call(StaffLotListView, 'post', path, user=self.editor,
                                       data=payload, kwargs=kwargs).status_code, status)
        self.assertFalse(StoreLot.objects.filter(branch=self.branch, lot_code='NEW-LOT').exists())
        self.assertEqual(self.call(StaffLotListView, 'post', path, user=self.editor,
                                   data=self.lot_payload(),
                                   kwargs={'branch_id': self.other_branch.pk}).status_code, 403)
