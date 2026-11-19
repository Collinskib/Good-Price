import re

from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.apps import apps
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_decode
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from dj_rest_auth.serializers import UserDetailsSerializer, LoginSerializer as BaseLoginSerializer

User = get_user_model()


# Kenyan mobile numbers: +254 followed by 9 digits starting with 7 or 1
# (07X XXX XXX / 01X XXX XXX in local format).
KE_PHONE_RE = re.compile(r'^\+254[17]\d{8}$')

INVALID_KE_PHONE_MSG = (
    "Please enter a valid Kenyan phone number (e.g. 0712 345 678 or +254 712 345 678)."
)


def normalize_phone_number(value):
    """Normalize a Kenyan phone number to +254XXXXXXXXX form.

    Accepts 07…/01… (local), 254… and +254… formats, with any spaces or
    punctuation stripped. Input that is not a valid Kenyan number is
    returned with formatting stripped but otherwise unchanged.
    """
    value = ''.join(ch for ch in (value or '') if ch.isdigit() or ch == '+')
    digits = value.lstrip('+')
    if digits.startswith('0'):
        digits = '254' + digits[1:]
    if KE_PHONE_RE.match('+' + digits):
        return '+' + digits
    return value


def is_valid_kenyan_phone_number(value):
    return bool(KE_PHONE_RE.match(value or ''))


def phone_number_variants(value):
    """All forms a phone number may be stored under (raw, +254… and 0…)."""
    raw = ''.join(ch for ch in (value or '') if ch.isdigit() or ch == '+')
    normalized = normalize_phone_number(value)
    variants = {raw, normalized}
    if is_valid_kenyan_phone_number(normalized):
        variants.add('0' + normalized[4:])
    return variants


class SimpleRegisterSerializer(serializers.Serializer):
    """
    Registration for customers: first name, last name and phone number
    are required. The phone number is not verified by SMS — instead the
    request must pass a human check (Cloudflare Turnstile when configured,
    otherwise a simple "I'm not a robot" checkbox). Email is optional.
    """
    first_name = serializers.CharField(max_length=150, required=True)
    last_name = serializers.CharField(max_length=150, required=True)
    phone_number = serializers.CharField(max_length=50, required=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=User.Role.choices),
        required=False,
        default=['buyer']
    )
    referral_code = serializers.CharField(max_length=20, required=False, allow_blank=True, write_only=True)
    terms_accepted = serializers.BooleanField(required=True)
    human_check = serializers.BooleanField(required=False, write_only=True)
    turnstile_token = serializers.CharField(required=False, allow_blank=True, write_only=True)

    def validate_phone_number(self, value):
        variants = phone_number_variants(value)
        value = normalize_phone_number(value)
        if not is_valid_kenyan_phone_number(value):
            raise serializers.ValidationError(INVALID_KE_PHONE_MSG)
        if User.objects.filter(phone_number__in=variants).exists():
            raise serializers.ValidationError("An account with this phone number already exists.")
        return value

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_terms_accepted(self, value):
        if not value:
            raise ValidationError(_("You must accept the Terms and Conditions to create an account."))
        return value

    def validate_referral_code(self, value):
        if not value:
            return value
        value = value.strip().upper()
        if not User.objects.filter(referral_code=value).exists():
            raise serializers.ValidationError("Invalid referral code.")
        return value

    def validate(self, attrs):
        from .turnstile import turnstile_enabled, verify_turnstile

        request = self.context.get('request')
        remoteip = request.META.get('REMOTE_ADDR') if request else None

        if turnstile_enabled():
            if not verify_turnstile(attrs.get('turnstile_token', ''), remoteip=remoteip):
                raise serializers.ValidationError(
                    {'turnstile_token': 'Human verification failed. Please try again.'}
                )
        elif not attrs.get('human_check'):
            raise serializers.ValidationError(
                {'human_check': 'Please confirm that you are not a robot.'}
            )
        return attrs

    def create(self, validated_data):
        validated_data.pop('human_check', None)
        validated_data.pop('turnstile_token', None)
        referral_code = validated_data.get('referral_code')
        referrer = None
        if referral_code:
            referrer = User.objects.filter(referral_code=referral_code).first()

        user = User(
            first_name=validated_data['first_name'],
            last_name=validated_data['last_name'],
            phone_number=validated_data['phone_number'],
            email=validated_data.get('email') or None,
            roles=validated_data.get('roles') or ['buyer'],
            terms_accepted=True,
            terms_accepted_at=timezone.now(),
            referred_by=referrer,
        )
        user.set_unusable_password()
        user.save()

        if referrer:
            from payments.services import WalletService
            referral_points = getattr(settings, 'REFERRAL_POINTS', 100)
            WalletService.add_points(
                referrer,
                referral_points,
                description=f"Referral reward for inviting {user.get_full_name() or user.phone_number}",
                order_reference=referral_code
            )

        return user


class OTPRequestSerializer(serializers.Serializer):
    """Request an SMS verification code for login, registration or password reset."""
    phone_number = serializers.CharField(max_length=50, required=True)
    purpose = serializers.ChoiceField(choices=['login', 'register', 'reset'])

    def validate_phone_number(self, value):
        value = normalize_phone_number(value)
        if not is_valid_kenyan_phone_number(value):
            raise serializers.ValidationError(INVALID_KE_PHONE_MSG)
        return value

    def validate(self, data):
        raw = self.initial_data.get('phone_number', data['phone_number'])
        exists = User.objects.filter(phone_number__in=phone_number_variants(raw)).exists()
        if data['purpose'] in ('login', 'reset') and not exists:
            raise serializers.ValidationError(
                "No account found with this phone number. Please create an account first."
            )
        if data['purpose'] == 'register' and exists:
            raise serializers.ValidationError(
                "An account with this phone number already exists."
            )
        return data


class PhonePasswordResetSerializer(serializers.Serializer):
    """Reset a password by verifying the account's phone number via SMS code."""
    phone_number = serializers.CharField(max_length=50, required=True)
    code = serializers.CharField(max_length=10, required=True)
    new_password = serializers.CharField(write_only=True)
    new_password_confirm = serializers.CharField(write_only=True)

    def validate_phone_number(self, value):
        value = normalize_phone_number(value)
        if not is_valid_kenyan_phone_number(value):
            raise serializers.ValidationError(INVALID_KE_PHONE_MSG)
        return value

    def validate(self, data):
        if data['new_password'] != data['new_password_confirm']:
            raise ValidationError({'new_password_confirm': _("Passwords don't match.")})

        raw = self.initial_data.get('phone_number', data['phone_number'])
        user = User.objects.filter(phone_number__in=phone_number_variants(raw)).first()
        if not user:
            raise ValidationError("No account found with this phone number.")
        if not user.is_active:
            raise ValidationError("This account has been deactivated.")

        try:
            validate_password(data['new_password'], user=user)
        except DjangoValidationError as exc:
            raise ValidationError({'new_password': exc.messages})

        from .models import PhoneOTP
        if not PhoneOTP.verify_code(
            data['phone_number'], PhoneOTP.Purpose.RESET, data.get('code', '')
        ):
            raise ValidationError({'code': 'Invalid or expired verification code.'})

        data['user'] = user
        return data


class PhoneLoginSerializer(serializers.Serializer):
    """
    Passwordless login by phone number. No SMS code is required — instead
    the request must pass a human check (Cloudflare Turnstile when
    configured, otherwise a simple "I'm not a robot" checkbox).
    """
    phone_number = serializers.CharField(max_length=50, required=True)
    human_check = serializers.BooleanField(required=False, write_only=True)
    turnstile_token = serializers.CharField(required=False, allow_blank=True, write_only=True)

    def validate_phone_number(self, value):
        value = normalize_phone_number(value)
        if not is_valid_kenyan_phone_number(value):
            raise serializers.ValidationError(INVALID_KE_PHONE_MSG)
        return value

    def validate(self, data):
        from .turnstile import turnstile_enabled, verify_turnstile

        request = self.context.get('request')
        remoteip = request.META.get('REMOTE_ADDR') if request else None

        if turnstile_enabled():
            if not verify_turnstile(data.get('turnstile_token', ''), remoteip=remoteip):
                raise serializers.ValidationError(
                    {'turnstile_token': 'Human verification failed. Please try again.'}
                )
        elif not data.get('human_check'):
            raise serializers.ValidationError(
                {'human_check': 'Please confirm that you are not a robot.'}
            )

        raw = self.initial_data.get('phone_number', data['phone_number'])
        user = User.objects.filter(phone_number__in=phone_number_variants(raw)).first()
        if not user:
            raise serializers.ValidationError(
                "No account found with this phone number. Please create an account first."
            )
        if not user.is_active:
            raise serializers.ValidationError("This account has been deactivated.")
        data['user'] = user
        return data


class CustomUserDetailsSerializer(UserDetailsSerializer):
    """
    Custom user details serializer that includes roles and wallet.
    """
    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=User.Role.choices),
        read_only=True
    )
    wallet_balance = serializers.SerializerMethodField()
    points_balance = serializers.SerializerMethodField()
    referral_code = serializers.CharField(read_only=True)
    referral_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'pk', 'username', 'email', 'first_name', 'last_name',
            'phone_number', 'roles', 'wallet_balance', 'points_balance',
            'referral_code', 'referral_count', 'customer_type'
        )
        read_only_fields = ('email', 'referral_code', 'customer_type')
    
    def _get_wallet(self, obj):
        try:
            Wallet = apps.get_model('payments', 'Wallet')
            wallet, _ = Wallet.objects.get_or_create(user=obj)
            return wallet
        except Exception:
            return None
    
    def get_wallet_balance(self, obj):
        wallet = self._get_wallet(obj)
        return str(wallet.balance) if wallet else '0.00'
    
    def get_points_balance(self, obj):
        wallet = self._get_wallet(obj)
        return wallet.points if wallet else 0

    def get_referral_count(self, obj):
        return obj.referrals.count()


class PasswordResetRequestSerializer(serializers.Serializer):
    """Serializer for requesting a password reset email."""
    email = serializers.EmailField(required=True)


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Serializer for confirming a password reset."""
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)
    new_password_confirm = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['new_password'] != data['new_password_confirm']:
            raise ValidationError({"new_password_confirm": _("Passwords don't match.")})

        try:
            uid = urlsafe_base64_decode(data['uid'].encode()).decode()
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            raise ValidationError(_('Invalid reset link.'))

        if not default_token_generator.check_token(user, data['token']):
            raise ValidationError(_('Invalid or expired reset link.'))

        try:
            validate_password(data['new_password'], user=user)
        except DjangoValidationError as exc:
            raise ValidationError({'new_password': exc.messages})

        data['user'] = user
        return data


class CustomLoginSerializer(BaseLoginSerializer):
    """
    Login serializer that accepts either a username or an email in the
    identifier field and does not enforce e-mail format validation, so users
    who enter their username or a mis-typed address still reach the
    authentication backend.
    """
    username = serializers.CharField(required=False, allow_blank=True)
    email = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        username = (attrs.get('username') or '').strip()
        email = (attrs.get('email') or '').strip()
        password = attrs.get('password', '')

        identifier = email or username
        if not identifier or not password:
            raise ValidationError(_('Must include login and password.'))

        # Try as an e-mail first, then as a username.
        user = self.authenticate(email=identifier, password=password)
        if not user:
            user = self.authenticate(username=identifier, password=password)

        if not user:
            raise ValidationError(_('Unable to log in with provided credentials.'))

        # Did we get back an active user?
        self.validate_auth_user_status(user)

        # If required, is the e-mail verified?
        if 'dj_rest_auth.registration' in settings.INSTALLED_APPS:
            self.validate_email_verification_status(user, email=identifier)

        attrs['user'] = user
        return attrs
