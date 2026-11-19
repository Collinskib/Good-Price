import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from catalog.models import ProductRequest, Category

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def buyer_user(db):
    return User.objects.create_user(
        email='buyer@example.com',
        username='buyer',
        password='testpass123',
        roles=['buyer']
    )


@pytest.fixture
def platform_admin_user(db):
    return User.objects.create_user(
        email='admin@example.com',
        username='admin',
        password='testpass123',
        roles=['platform_admin']
    )


@pytest.fixture
def category(db):
    return Category.objects.create(name='Electronics', slug='electronics')


@pytest.fixture
def product_request(db, buyer_user, category):
    return ProductRequest.objects.create(
        user=buyer_user,
        title='Wireless Headphones',
        description='Looking for noise cancelling over-ear headphones',
        category=category
    )


class TestProductRequestCreate:
    def test_buyer_can_request_product(self, api_client, buyer_user, category):
        api_client.force_authenticate(user=buyer_user)
        data = {
            'title': 'Smart Watch',
            'description': 'A waterproof smart watch with GPS',
            'category': category.slug,
        }
        response = api_client.post('/catalog/products/request/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert ProductRequest.objects.filter(user=buyer_user, title='Smart Watch').exists()

    def test_unauthenticated_user_cannot_request(self, api_client, category):
        data = {
            'title': 'Smart Watch',
            'description': 'A waterproof smart watch with GPS',
            'category': category.slug,
        }
        response = api_client.post('/catalog/products/request/', data)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_request_status_defaults_to_pending(self, api_client, buyer_user, category):
        api_client.force_authenticate(user=buyer_user)
        data = {'title': 'Smart Watch', 'description': 'GPS watch', 'category': category.slug}
        response = api_client.post('/catalog/products/request/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['status'] == 'pending'


class TestProductRequestList:
    def test_user_sees_only_own_requests(self, api_client, buyer_user, product_request, db):
        other = User.objects.create_user(
            email='other@example.com',
            username='other',
            password='testpass123',
            roles=['buyer']
        )
        ProductRequest.objects.create(user=other, title='Another Request')

        api_client.force_authenticate(user=buyer_user)
        response = api_client.get('/catalog/products/request/')
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['title'] == product_request.title

    def test_admin_can_list_all_requests(self, api_client, platform_admin_user, buyer_user, product_request, db):
        ProductRequest.objects.create(user=buyer_user, title='Second Request')
        api_client.force_authenticate(user=platform_admin_user)
        response = api_client.get('/catalog/products/request/all/')
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2


class TestProductRequestRetrieve:
    def test_user_can_view_own_request(self, api_client, buyer_user, product_request):
        api_client.force_authenticate(user=buyer_user)
        response = api_client.get(f'/catalog/products/request/{product_request.id}/')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['title'] == product_request.title

    def test_user_cannot_view_other_request(self, api_client, buyer_user, product_request, db):
        other = User.objects.create_user(
            email='other@example.com',
            username='other',
            password='testpass123',
            roles=['buyer']
        )
        api_client.force_authenticate(user=other)
        response = api_client.get(f'/catalog/products/request/{product_request.id}/')
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_admin_can_view_any_request(self, api_client, platform_admin_user, product_request):
        api_client.force_authenticate(user=platform_admin_user)
        response = api_client.get(f'/catalog/products/request/{product_request.id}/')
        assert response.status_code == status.HTTP_200_OK


class TestProductRequestUpdate:
    def test_admin_can_update_status(self, api_client, platform_admin_user, product_request):
        api_client.force_authenticate(user=platform_admin_user)
        data = {'status': 'approved', 'admin_notes': 'Added to roadmap'}
        response = api_client.patch(f'/catalog/products/request/{product_request.id}/', data)
        assert response.status_code == status.HTTP_200_OK
        product_request.refresh_from_db()
        assert product_request.status == 'approved'
        assert product_request.admin_notes == 'Added to roadmap'

    def test_user_cannot_update_status(self, api_client, buyer_user, product_request):
        api_client.force_authenticate(user=buyer_user)
        data = {'status': 'approved'}
        response = api_client.patch(f'/catalog/products/request/{product_request.id}/', data)
        assert response.status_code == status.HTTP_403_FORBIDDEN
