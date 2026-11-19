import pytest
from django.contrib.auth import get_user_model
from accounts.models import PhoneOTP
from accounts.serializers import normalize_phone_number
from rest_framework.test import APIClient
from rest_framework import status

User = get_user_model()

PHONE_NUMBER = '+254712345678'


def request_otp(api_client, purpose, phone=PHONE_NUMBER):
    resp = api_client.post('/auth/api/otp/request/', {'phone_number': phone, 'purpose': purpose})
    assert resp.status_code == status.HTTP_200_OK
    return PhoneOTP.objects.filter(
        phone_number=normalize_phone_number(phone), purpose=purpose
    ).first().code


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
def store_owner_user(db):
    return User.objects.create_user(
        email='storeowner@example.com',
        username='storeowner',
        password='testpass123',
        roles=['store_owner']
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
def multi_role_user(db):
    return User.objects.create_user(
        email='multi@example.com',
        username='multi',
        password='testpass123',
        roles=['buyer', 'store_owner']
    )


class TestRegistration:
    def test_register_buyer(self, api_client, db):
        data = {
            'first_name': 'New',
            'last_name': 'Buyer',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'newbuyer@example.com',
            'terms_accepted': True,
            'roles': ['buyer']
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(email='newbuyer@example.com').exists()
        
        user = User.objects.get(email='newbuyer@example.com')
        assert user.is_buyer()
        assert not user.is_store_owner()
        assert not user.is_platform_admin()

    def test_register_store_owner(self, api_client, db):
        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'newstore@example.com',
            'terms_accepted': True,
            'roles': ['store_owner']
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(email='newstore@example.com').exists()
        
        user = User.objects.get(email='newstore@example.com')
        assert not user.is_buyer()
        assert user.is_store_owner()
        assert not user.is_platform_admin()

    def test_register_platform_admin(self, api_client, db):
        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'newadmin@example.com',
            'terms_accepted': True,
            'roles': ['platform_admin']
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(email='newadmin@example.com').exists()
        
        user = User.objects.get(email='newadmin@example.com')
        assert not user.is_buyer()
        assert not user.is_store_owner()
        assert user.is_platform_admin()

    def test_register_multi_role(self, api_client, db):
        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'multinew@example.com',
            'terms_accepted': True,
            'roles': ['buyer', 'store_owner']
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(email='multinew@example.com').exists()
        
        user = User.objects.get(email='multinew@example.com')
        assert user.is_buyer()
        assert user.is_store_owner()
        assert not user.is_platform_admin()

    def test_register_default_role(self, api_client, db):
        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'default@example.com',
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(email='default@example.com').exists()
        
        user = User.objects.get(email='default@example.com')
        assert user.is_buyer()  # Default role

    def test_register_duplicate_phone_rejected(self, api_client, db):
        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_without_email(self, api_client, db):
        data = {
            'first_name': 'No',
            'last_name': 'Email',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.email is None
        assert not user.has_usable_password()

    def test_register_saves_phone_number(self, api_client, db):
        data = {
            'first_name': 'Phone',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'phoneuser@example.com',
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        user = User.objects.get(email='phoneuser@example.com')
        assert user.phone_number == PHONE_NUMBER
        assert user.terms_accepted is True
        assert user.terms_accepted_at is not None

    def test_register_requires_terms_accepted(self, api_client, db):
        data = {
            'first_name': 'No',
            'last_name': 'Terms',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'noterms@example.com',
            'terms_accepted': False,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.filter(email='noterms@example.com').exists()

    def test_register_with_local_kenyan_number(self, api_client, db):
        data = {
            'first_name': 'Local',
            'last_name': 'User',
            'phone_number': '0712 345 678',
            'human_check': True,
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(phone_number=PHONE_NUMBER).exists()

    def test_register_with_254_no_plus(self, api_client, db):
        data = {
            'first_name': 'Local',
            'last_name': 'User',
            'phone_number': '254712345678',
            'human_check': True,
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(phone_number=PHONE_NUMBER).exists()

    def test_register_rejects_non_kenyan_number(self, api_client, db):
        data = {
            'first_name': 'Foreign',
            'last_name': 'User',
            'phone_number': '+15551234567',
            'human_check': True,
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_rejects_invalid_kenyan_number(self, api_client, db):
        for phone in ('07123', '0812345678', '07123456789'):
            data = {
                'first_name': 'Bad',
                'last_name': 'Phone',
                'phone_number': phone,
                'human_check': True,
                'terms_accepted': True,
            }
            response = api_client.post('/auth/api/register/', data)
            assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_duplicate_across_formats_rejected(self, api_client, db):
        User.objects.create_user(
            email='existing@example.com',
            username='existing',
            phone_number='0712345678',
            roles=['buyer'],
        )
        data = {
            'first_name': 'Dup',
            'last_name': 'User',
            'phone_number': '+254712345678',
            'human_check': True,
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_requires_human_check(self, api_client, db):
        data = {
            'first_name': 'Bot',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'email': 'bot@example.com',
            'terms_accepted': True,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'human_check' in response.data
        assert not User.objects.filter(email='bot@example.com').exists()


class TestLogin:
    def test_login_with_email(self, api_client, buyer_user):
        data = {
            'username': 'buyer@example.com',
            'password': 'testpass123'
        }
        response = api_client.post('/auth/api/login/', data)
        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.data
        assert 'refresh' in response.data

    def test_login_with_username(self, api_client, buyer_user):
        data = {
            'username': 'buyer',
            'password': 'testpass123'
        }
        response = api_client.post('/auth/api/login/', data)
        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.data
        assert 'refresh' in response.data

    def test_login_invalid_credentials(self, api_client, buyer_user):
        data = {
            'username': 'buyer@example.com',
            'password': 'wrongpass'
        }
        response = api_client.post('/auth/api/login/', data)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestPhoneLogin:
    def test_phone_login(self, api_client, db):
        user = User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': PHONE_NUMBER, 'human_check': True
        })
        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.data
        assert 'refresh' in response.data
        assert response.data['user']['id'] == user.id

    def test_phone_login_normalizes_number(self, api_client, db):
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': '+254 712 345 678', 'human_check': True
        })
        assert response.status_code == status.HTTP_200_OK

    def test_phone_login_local_format(self, api_client, db):
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': '0712 345 678', 'human_check': True
        })
        assert response.status_code == status.HTTP_200_OK

    def test_phone_login_international_format_for_local_account(self, api_client, db):
        """An account stored as 07… can still log in with +254…"""
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number='0712345678',
            roles=['buyer'],
        )
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': PHONE_NUMBER, 'human_check': True
        })
        assert response.status_code == status.HTTP_200_OK

    def test_phone_login_unknown_number(self, api_client, db):
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': PHONE_NUMBER, 'human_check': True
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_phone_login_inactive_user(self, api_client, db):
        User.objects.create_user(
            email='inactive@example.com',
            username='inactiveuser',
            phone_number=PHONE_NUMBER,
            is_active=False,
        )
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': PHONE_NUMBER, 'human_check': True
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_phone_login_requires_human_check(self, api_client, db):
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        response = api_client.post('/auth/api/login/phone/', {
            'phone_number': PHONE_NUMBER
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestOTPRequest:
    def test_request_login_otp(self, api_client, db):
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        code = request_otp(api_client, 'login')
        assert len(code) == 6

    def test_request_register_otp(self, api_client, db):
        code = request_otp(api_client, 'register')
        assert len(code) == 6

    def test_request_login_otp_unknown_number(self, api_client, db):
        response = api_client.post('/auth/api/otp/request/', {
            'phone_number': PHONE_NUMBER, 'purpose': 'login'
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_request_register_otp_existing_number(self, api_client, db):
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        response = api_client.post('/auth/api/otp/request/', {
            'phone_number': PHONE_NUMBER, 'purpose': 'register'
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_request_reset_otp(self, api_client, db):
        User.objects.create_user(
            email='phone@example.com',
            username='phoneuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        code = request_otp(api_client, 'reset')
        assert len(code) == 6

    def test_request_reset_otp_unknown_number(self, api_client, db):
        response = api_client.post('/auth/api/otp/request/', {
            'phone_number': PHONE_NUMBER, 'purpose': 'reset'
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_otp_resend_rate_limited(self, api_client, db):
        from django.test import override_settings
        with override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}):
            User.objects.create_user(
                email='phone@example.com',
                username='phoneuser',
                phone_number=PHONE_NUMBER,
                roles=['buyer'],
            )
            first = api_client.post('/auth/api/otp/request/', {
                'phone_number': PHONE_NUMBER, 'purpose': 'login'
            })
            assert first.status_code == status.HTTP_200_OK
            second = api_client.post('/auth/api/otp/request/', {
                'phone_number': PHONE_NUMBER, 'purpose': 'login'
            })
            assert second.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    def test_request_otp_invalid_purpose(self, api_client, db):
        response = api_client.post('/auth/api/otp/request/', {
            'phone_number': PHONE_NUMBER, 'purpose': 'bogus'
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestPhonePasswordReset:
    def test_reset_password_by_phone(self, api_client, db):
        user = User.objects.create_user(
            email='reset@example.com',
            username='resetuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        code = request_otp(api_client, 'reset')
        response = api_client.post('/auth/api/password/reset/phone/', {
            'phone_number': PHONE_NUMBER,
            'code': code,
            'new_password': 'NewPass123!',
            'new_password_confirm': 'NewPass123!',
        })
        assert response.status_code == status.HTTP_200_OK
        assert 'access' in response.data
        user.refresh_from_db()
        assert user.check_password('NewPass123!')

    def test_reset_password_wrong_code(self, api_client, db):
        user = User.objects.create_user(
            email='reset@example.com',
            username='resetuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        request_otp(api_client, 'reset')
        response = api_client.post('/auth/api/password/reset/phone/', {
            'phone_number': PHONE_NUMBER,
            'code': '000000',
            'new_password': 'NewPass123!',
            'new_password_confirm': 'NewPass123!',
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert not user.check_password('NewPass123!')

    def test_reset_password_mismatch(self, api_client, db):
        User.objects.create_user(
            email='reset@example.com',
            username='resetuser',
            phone_number=PHONE_NUMBER,
            roles=['buyer'],
        )
        request_otp(api_client, 'reset')
        response = api_client.post('/auth/api/password/reset/phone/', {
            'phone_number': PHONE_NUMBER,
            'code': PhoneOTP.objects.filter(phone_number=PHONE_NUMBER, purpose='reset').first().code,
            'new_password': 'NewPass123!',
            'new_password_confirm': 'Different123!',
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_reset_password_unknown_number(self, api_client, db):
        response = api_client.post('/auth/api/password/reset/phone/', {
            'phone_number': PHONE_NUMBER,
            'code': '000000',
            'new_password': 'NewPass123!',
            'new_password_confirm': 'NewPass123!',
        })
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestLogout:
    def test_logout(self, api_client, buyer_user):
        # First login
        login_data = {
            'username': 'buyer@example.com',
            'password': 'testpass123'
        }
        login_response = api_client.post('/auth/api/login/', login_data)
        refresh_token = login_response.data['refresh']
        
        # Then logout
        api_client.force_authenticate(user=buyer_user)
        logout_data = {'refresh': refresh_token}
        response = api_client.post('/auth/api/logout/', logout_data)
        assert response.status_code == status.HTTP_200_OK


class TestUserPermissions:
    def test_buyer_permission(self, api_client, buyer_user):
        api_client.force_authenticate(user=buyer_user)
        assert buyer_user.is_buyer()
        assert not buyer_user.is_store_owner()
        assert not buyer_user.is_platform_admin()

    def test_store_owner_permission(self, api_client, store_owner_user):
        api_client.force_authenticate(user=store_owner_user)
        assert not store_owner_user.is_buyer()
        assert store_owner_user.is_store_owner()
        assert not store_owner_user.is_platform_admin()

    def test_platform_admin_permission(self, api_client, platform_admin_user):
        api_client.force_authenticate(user=platform_admin_user)
        assert not platform_admin_user.is_buyer()
        assert not platform_admin_user.is_store_owner()
        assert platform_admin_user.is_platform_admin()

    def test_multi_role_permissions(self, api_client, multi_role_user):
        api_client.force_authenticate(user=multi_role_user)
        assert multi_role_user.is_buyer()
        assert multi_role_user.is_store_owner()
        assert not multi_role_user.is_platform_admin()


class TestUserProfile:
    def test_get_profile(self, api_client, buyer_user):
        api_client.force_authenticate(user=buyer_user)
        response = api_client.get('/auth/api/profile/')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['email'] == 'buyer@example.com'
        assert 'buyer' in response.data['roles']

    def test_update_profile(self, api_client, buyer_user):
        api_client.force_authenticate(user=buyer_user)
        data = {
            'first_name': 'John',
            'last_name': 'Doe'
        }
        response = api_client.put('/auth/api/profile/', data)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['first_name'] == 'John'
        assert response.data['last_name'] == 'Doe'

    def test_unauthenticated_profile_access(self, api_client):
        response = api_client.get('/auth/api/profile/')
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestRoleManagement:
    def test_add_role(self, buyer_user, db):
        initial_roles = buyer_user.roles.copy()
        buyer_user.add_role('store_owner')
        buyer_user.refresh_from_db()
        assert len(buyer_user.roles) == len(initial_roles) + 1
        assert 'store_owner' in buyer_user.roles

    def test_remove_role(self, multi_role_user, db):
        initial_roles = multi_role_user.roles.copy()
        multi_role_user.remove_role('store_owner')
        multi_role_user.refresh_from_db()
        assert len(multi_role_user.roles) == len(initial_roles) - 1
        assert 'store_owner' not in multi_role_user.roles

    def test_has_role(self, buyer_user):
        assert buyer_user.has_role('buyer')
        assert not buyer_user.has_role('store_owner')


class TestReferralProgram:
    def test_new_user_has_referral_code(self, buyer_user):
        assert buyer_user.referral_code
        assert len(buyer_user.referral_code) >= 8

    def test_register_with_referral_code_awards_points(self, api_client, buyer_user, db):
        from payments.models import Wallet

        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'referred@example.com',
            'terms_accepted': True,
            'referral_code': buyer_user.referral_code,
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_201_CREATED

        new_user = User.objects.get(email='referred@example.com')
        assert new_user.referred_by == buyer_user

        wallet = Wallet.objects.get(user=buyer_user)
        assert wallet.points == 100

    def test_register_with_invalid_referral_code_fails(self, api_client, db):
        data = {
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': PHONE_NUMBER,
            'human_check': True,
            'email': 'badref@example.com',
            'terms_accepted': True,
            'referral_code': 'NONEXISTENT',
        }
        response = api_client.post('/auth/api/register/', data)
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_profile_includes_referral_code(self, api_client, buyer_user):
        api_client.force_authenticate(user=buyer_user)
        response = api_client.get('/auth/api/profile/')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['referral_code'] == buyer_user.referral_code
        assert response.data['referral_count'] == 0

    def test_referral_info_endpoint(self, api_client, buyer_user):
        api_client.force_authenticate(user=buyer_user)
        response = api_client.get('/auth/api/referral/')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['referral_code'] == buyer_user.referral_code
        assert 'share_url' in response.data