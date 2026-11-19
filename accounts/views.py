from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.renderers import JSONRenderer
from django.conf import settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.contrib.auth.tokens import default_token_generator
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from dj_rest_auth.views import (
    LogoutView,
    PasswordChangeView,
    LoginView as BaseDjLoginView,
)
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model, login
from django.core.mail import send_mail
from .serializers import (
    SimpleRegisterSerializer,
    PhoneLoginSerializer,
    OTPRequestSerializer,
    PhonePasswordResetSerializer,
    CustomUserDetailsSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
)
from payments.services import WalletService

User = get_user_model()


MODEL_BACKEND = 'accounts.backends.FlexibleAuthBackend'


def _token_response(user, status_code=200):
    """Build a response containing a JWT pair and basic user data."""
    refresh = RefreshToken.for_user(user)
    return Response({
        'access': str(refresh.access_token),
        'refresh': str(refresh),
        'user': {
            'id': user.id,
            'email': user.email,
            'username': user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'phone_number': user.phone_number,
            'roles': user.roles,
            'customer_type': user.customer_type,
        },
    }, status=status_code)


class CustomRegisterView(APIView):
    """
    Passwordless registration: first name, last name and phone number.
    Email is optional. Logs the new user in immediately.
    """
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = SimpleRegisterSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request, user, backend=MODEL_BACKEND)
        return _token_response(user, status_code=201)


class OTPRequestView(APIView):
    """
    POST /auth/api/otp/request/ - Send an SMS verification code for the
    given phone number and purpose ('login' or 'register').
    """
    permission_classes = [AllowAny]

    # Rate limits to prevent SMS abuse (stored in the configured cache;
    # locmem in dev — use Redis/Memcached in production for multi-process limits)
    MIN_RESEND_SECONDS = 60        # between sends to the same number
    MAX_PER_PHONE_HOUR = 5
    MAX_PER_IP_HOUR = 20

    def _throttle_error(self, request, phone, purpose):
        from django.core.cache import cache

        phone_key = f'otp:last:{phone}:{purpose}'
        phone_hour_key = f'otp:hour:{phone}:{purpose}'
        ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', '')
        ip_key = f'otp:ip:{ip}'

        if cache.get(phone_key):
            return 'Please wait a minute before requesting another code.'

        if cache.get(phone_hour_key, 0) >= self.MAX_PER_PHONE_HOUR:
            return 'Too many verification codes requested for this number. Please try again later.'
        if cache.get(ip_key, 0) >= self.MAX_PER_IP_HOUR:
            return 'Too many verification codes requested. Please try again later.'
        return None

    def _record_send(self, request, phone, purpose):
        from django.core.cache import cache

        ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', '')
        for key, limit, ttl in (
            (f'otp:hour:{phone}:{purpose}', self.MAX_PER_PHONE_HOUR, 3600),
            (f'otp:ip:{ip}', self.MAX_PER_IP_HOUR, 3600),
        ):
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, ttl)
        cache.set(f'otp:last:{phone}:{purpose}', True, self.MIN_RESEND_SECONDS)

    def post(self, request, *args, **kwargs):
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data['phone_number']
        purpose = serializer.validated_data['purpose']
        throttle_msg = self._throttle_error(request, phone, purpose)
        if throttle_msg:
            return Response({'error': throttle_msg}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        from .models import PhoneOTP
        otp = PhoneOTP.issue(
            serializer.validated_data['phone_number'],
            serializer.validated_data['purpose'],
        )

        from notifications.sms_backends import send_sms
        result = send_sms(
            otp.phone_number,
            f'Your Geopa Phone accessories Kenya verification code is {otp.code}. '
            f'It expires in {getattr(settings, "PHONE_OTP_TTL_MINUTES", 10)} minutes.',
        )
        self._record_send(request, otp.phone_number, purpose)
        if not result.get('success'):
            return Response(
                {'error': 'Could not send the verification code. Please try again.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response({'detail': 'Verification code sent.'})


class PhonePasswordResetView(APIView):
    """
    POST /auth/api/password/reset/phone/ - Reset a password after verifying
    the account's phone number with an SMS code. Logs the user in.
    """
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = PhonePasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        user.set_password(serializer.validated_data['new_password'])
        user.save()
        login(request, user, backend=MODEL_BACKEND)
        return _token_response(user)


class PhoneLoginView(APIView):
    """
    Passwordless login: identify the account by phone number (in any
    Kenyan format — 07… and +254… resolve to the same account), pass a
    human check and start a session. No password is required.
    """
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = PhoneLoginSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        login(request, user, backend=MODEL_BACKEND)
        return _token_response(user)


class CustomLoginView(TokenObtainPairView):
    """
    Custom login view that accepts email or username.
    """
    def post(self, request, *args, **kwargs):
        # Accept any identifier (phone number, email or username) in whatever
        # field the client sent, and normalise it to the USERNAME_FIELD
        # (phone_number) expected by the JWT serializer. The auth backend
        # resolves it to the right account.
        identifier = (
            request.data.get('phone_number')
            or request.data.get('email')
            or request.data.get('username')
        )
        user = None
        if identifier:
            payload = request.data.copy()
            payload['phone_number'] = identifier
            payload.pop('username', None)
            payload.pop('email', None)
            request._full_data = payload

        response = super().post(request, *args, **kwargs)

        if response.status_code == 200:
            user = getattr(self.get_serializer(), 'user', None)
            if user is None and identifier:
                user = (
                    User.objects.filter(phone_number=identifier).first()
                    or User.objects.filter(email__iexact=identifier).first()
                    or User.objects.filter(username=identifier).first()
                )
            if user is not None:
                login(request, user, backend=MODEL_BACKEND)

        # Add user data to response
        if response.status_code == 200 and user:
            from payments.services import WalletService
            wallet = WalletService.get_or_create_wallet(user)
            response.data['user'] = {
                'id': user.id,
                'email': user.email,
                'username': user.username,
                'phone_number': user.phone_number,
                'roles': user.roles,
                'wallet_balance': str(wallet.balance),
                'points_balance': wallet.points,
                'customer_type': user.customer_type,
            }

        return response


class CustomLogoutView(APIView):
    """
    Custom logout view that blacklists the refresh token.
    """
    permission_classes = [IsAuthenticated]
    
    def post(self, request, *args, **kwargs):
        try:
            refresh_token = request.data.get('refresh')
            if refresh_token:
                token = RefreshToken(refresh_token)
                token.blacklist()
        except Exception as e:
            pass
        return Response({'detail': 'Successfully logged out.'})


class PasswordResetRequestView(APIView):
    """
    Handle password reset requests for all users.
    Renders the password reset template on GET and emails a reset link on POST.
    """
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]
    template_name = 'accounts/password_reset.html'

    def get(self, request):
        return render(request, self.template_name, {})

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email'].lower().strip()
        user = User.objects.filter(email__iexact=email).first()

        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = request.build_absolute_uri(
                reverse('accounts:password_reset_confirm', kwargs={'uidb64': uid, 'token': token})
            )
            send_mail(
                subject='Password reset request',
                message=(
                    f'Hi {user.get_full_name() or user.email},\n\n'
                    f'You requested to reset your password. Click the link below to set a new password:\n\n'
                    f'{reset_url}\n\n'
                    f'If you did not request this, please ignore this email.\n\n'
                    f'This link will expire shortly.'
                ),
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@goodprice.com'),
                recipient_list=[user.email],
                fail_silently=True,
            )

        return Response({'detail': 'If an account exists, a password reset email has been sent.'})


class PasswordResetConfirmView(APIView):
    """
    Render the password reset confirmation template on GET.
    Reset the user's password on POST.
    """
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]
    template_name = 'accounts/password_reset_confirm.html'

    def get(self, request, uidb64, token):
        valid = self._validate_token(uidb64, token)
        return render(request, self.template_name, {'valid': valid, 'uid': uidb64, 'token': token})

    def post(self, request, *args, **kwargs):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        user.set_password(serializer.validated_data['new_password'])
        user.save()
        return Response({'detail': 'Password has been reset successfully.'})

    def _validate_token(self, uidb64, token):
        try:
            uid = urlsafe_base64_decode(uidb64).decode()
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return False
        return default_token_generator.check_token(user, token)


class CustomPasswordChangeView(PasswordChangeView):
    """
    Custom password change view.
    """
    pass


class UserProfileView(APIView):
    """
    View to get and update user profile.
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        serializer = CustomUserDetailsSerializer(request.user)
        return Response(serializer.data)
    
    def put(self, request):
        serializer = CustomUserDetailsSerializer(
            request.user, 
            data=request.data, 
            partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ReferralInfoView(APIView):
    """
    View to get the current user's referral code and stats.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = CustomUserDetailsSerializer(request.user)
        return Response({
            'referral_code': serializer.data['referral_code'],
            'referral_count': serializer.data['referral_count'],
            'points_balance': serializer.data['points_balance'],
            'share_url': f"{request.scheme}://{request.get_host()}/auth/register/?ref={request.user.referral_code}",
        })


# ============================================================================
# Template Views
# ============================================================================

def login_view(request):
    """
    Template view for login page.
    """
    from .turnstile import turnstile_enabled
    return render(request, 'accounts/login.html', {
        'turnstile_enabled': turnstile_enabled(),
        'turnstile_site_key': getattr(settings, 'TURNSTILE_SITE_KEY', ''),
    })


def logout_view(request):
    """
    Template view for logging out of the session.
    """
    from django.contrib.auth import logout
    if request.method == 'POST':
        logout(request)
    return redirect('home')


def register_view(request):
    """
    Template view for registration page.
    """
    from .turnstile import turnstile_enabled
    return render(request, 'accounts/register.html', {
        'turnstile_enabled': turnstile_enabled(),
        'turnstile_site_key': getattr(settings, 'TURNSTILE_SITE_KEY', ''),
    })


def password_reset_done_view(request):
    """
    Template view for password reset done page.
    """
    return render(request, 'accounts/password_reset_done.html')


@login_required
def profile_view(request):
    """
    Template view for user profile page.
    """
    wallet = WalletService.get_or_create_wallet(request.user)
    context = {
        'user': request.user,
        'wallet': wallet,
    }
    return render(request, 'accounts/profile.html', context)


@login_required
def order_history_view(request):
    """
    Template view for order history page.
    """
    from orders.models import Order
    
    orders = Order.objects.filter(
        user=request.user
    ).select_related(
        'shipping_address'
    ).prefetch_related(
        'items__store',
        'items__product'
    ).order_by('-created_at')
    
    return render(request, 'accounts/order_history.html', {'orders': orders})


@login_required
def order_detail_view(request, order_number):
    """
    Template view for order detail page.
    """
    from orders.models import Order, OrderStatusHistory
    from catalog.models import Review
    
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    
    # Get order items with status history
    items = order.items.select_related(
        'store', 'product', 'variant'
    ).prefetch_related('status_history').all()
    
    # Check which items can be reviewed (delivered and not yet reviewed)
    for item in items:
        item.can_review = Review.can_review(request.user, item.product)
        item.has_reviewed = Review.has_reviewed(request.user, item.product)
    
    # Get status history for each item
    for item in items:
        item.status_timeline = item.status_history.order_by('-changed_at')
    
    context = {
        'order': order,
        'items': items,
    }
    
    return render(request, 'accounts/order_detail.html', context)


@login_required
def account_settings_view(request):
    """
    Template view for account settings page.
    """
    from orders.models import Address
    
    addresses = Address.objects.filter(
        user=request.user
    ).order_by('-is_default', '-created_at')
    
    context = {
        'user': request.user,
        'addresses': addresses,
    }
    
    return render(request, 'accounts/account_settings.html', context)


@login_required
def referrals_view(request):
    """
    Template view for the customer referrals and loyalty points page.
    """
    from payments.models import PointsTransaction
    from django.conf import settings

    wallet = WalletService.get_or_create_wallet(request.user)
    referrals = request.user.referrals.all().order_by('-date_joined')[:50]
    points_transactions = PointsTransaction.objects.filter(
        user=request.user
    ).order_by('-created_at')[:20]

    share_url = request.build_absolute_uri(
        f"/auth/register/?ref={request.user.referral_code}"
    )

    context = {
        'wallet': wallet,
        'referral_code': request.user.referral_code,
        'referral_count': request.user.referrals.count(),
        'referrals': referrals,
        'points_transactions': points_transactions,
        'share_url': share_url,
        'referral_points': getattr(settings, 'REFERRAL_POINTS', 100),
    }
    return render(request, 'accounts/referrals.html', context)


class DjRestAuthLoginView(BaseDjLoginView):
    """
    dj-rest-auth login view without session authentication so that a user
    who is already logged in can re-post the login form without a CSRF
    failure. CSRF is not required for a public credential-based endpoint.
    """
    authentication_classes = []