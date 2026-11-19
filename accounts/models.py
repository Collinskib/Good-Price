import secrets
import string

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Manager where the phone number is the unique login identifier."""

    use_in_migrations = True

    def _create_user(self, phone_number, email, password, **extra_fields):
        user = self.model(
            phone_number=phone_number or None,
            email=email or None,
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, phone_number=None, email=None, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(phone_number, email, password, **extra_fields)

    def create_superuser(self, phone_number=None, email=None, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        return self._create_user(phone_number, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        BUYER = 'buyer', 'Buyer'
        STORE_OWNER = 'store_owner', 'Store Owner'
        PLATFORM_ADMIN = 'platform_admin', 'Platform Admin'

    email = models.EmailField(unique=True, null=True, blank=True)
    phone_number = models.CharField(max_length=50, unique=True, null=True, blank=True, default=None)
    roles = models.JSONField(default=list, help_text="List of user roles")

    terms_accepted = models.BooleanField(
        default=False,
        help_text="Whether the user has accepted the Terms and Conditions",
    )
    terms_accepted_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when the user accepted the Terms and Conditions",
    )

    referral_code = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        unique=True,
        db_index=True,
        help_text="Unique code used to invite new users"
    )
    referred_by = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='referrals',
        help_text="User who referred this user"
    )

    class CustomerType(models.TextChoices):
        RETAIL = 'retail', 'Retail Customer'
        WHOLESALE = 'wholesale', 'Wholesale Customer'

    customer_type = models.CharField(
        max_length=20,
        choices=CustomerType.choices,
        default=CustomerType.WHOLESALE,
        db_index=True,
        help_text="All customers are wholesale customers"
    )
    objects = UserManager()

    USERNAME_FIELD = 'phone_number'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.phone_number or self.username or self.email or f'User {self.pk}'

    def generate_referral_code(self):
        """Generate a unique referral code for this user."""
        chars = string.ascii_uppercase + string.digits
        queryset = self.__class__.objects.all()
        if self.pk:
            queryset = queryset.exclude(pk=self.pk)
        for _ in range(10):
            code = ''.join(secrets.choice(chars) for _ in range(8))
            if not queryset.filter(referral_code=code).exists():
                return code
        # Fallback with extra randomness if collisions keep happening
        return ''.join(secrets.choice(chars) for _ in range(12))

    def generate_username(self):
        """Generate a unique username for accounts that don't set one."""
        chars = string.ascii_lowercase + string.digits
        for _ in range(10):
            candidate = 'user_' + ''.join(secrets.choice(chars) for _ in range(8))
            if not self.__class__.objects.filter(username=candidate).exists():
                return candidate
        return 'user_' + ''.join(secrets.choice(chars) for _ in range(12))

    def save(self, *args, **kwargs):
        # Normalise optional fields to NULL so uniqueness constraints are not
        # violated by multiple empty strings.
        if self.email == '':
            self.email = None
        if self.phone_number == '':
            self.phone_number = None
        if not self.username:
            self.username = self.generate_username()
        if not self.referral_code:
            self.referral_code = self.generate_referral_code()
        super().save(*args, **kwargs)

    class Meta:
        db_table = 'auth_user'
        verbose_name = 'User'
        verbose_name_plural = 'Users'
    
    def has_role(self, role):
        return role in self.roles
    
    def add_role(self, role):
        if role not in self.roles:
            self.roles.append(role)
            self.save()
    
    def remove_role(self, role):
        if role in self.roles:
            self.roles.remove(role)
            self.save()
    
    def is_buyer(self):
        return self.has_role(self.Role.BUYER)
    
    def is_store_owner(self):
        return self.has_role(self.Role.STORE_OWNER)
    
    def is_platform_admin(self):
        return self.has_role(self.Role.PLATFORM_ADMIN)

    def is_wholesale_customer(self):
        return self.customer_type == self.CustomerType.WHOLESALE


class WholesaleBuyerManager(BaseUserManager):
    def get_queryset(self):
        return super().get_queryset().filter(customer_type=User.CustomerType.WHOLESALE)


class WholesaleBuyer(User):
    """Proxy model for managing wholesale buyers separately in the admin."""
    objects = WholesaleBuyerManager()

    class Meta:
        proxy = True
        verbose_name = 'Wholesale Buyer'
        verbose_name_plural = 'Wholesale Buyers'


class PhoneOTP(models.Model):
    """One-time code sent by SMS to verify a phone number."""

    class Purpose(models.TextChoices):
        LOGIN = 'login', 'Login'
        REGISTER = 'register', 'Register'
        RESET = 'reset', 'Password Reset'

    phone_number = models.CharField(max_length=20, db_index=True)
    code = models.CharField(max_length=10)
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    expires_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    consumed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @classmethod
    def issue(cls, phone_number, purpose):
        """Invalidate previous codes for this phone/purpose and create a new one."""
        from django.conf import settings
        from django.utils import timezone
        from datetime import timedelta

        cls.objects.filter(
            phone_number=phone_number, purpose=purpose, consumed=False
        ).update(consumed=True)
        length = getattr(settings, 'PHONE_OTP_LENGTH', 6)
        code = ''.join(secrets.choice(string.digits) for _ in range(length))
        ttl = getattr(settings, 'PHONE_OTP_TTL_MINUTES', 10)
        return cls.objects.create(
            phone_number=phone_number,
            code=code,
            purpose=purpose,
            expires_at=timezone.now() + timedelta(minutes=ttl),
        )

    def verify(self, code):
        """Check a submitted code. Consumes the OTP on success."""
        from django.conf import settings
        from django.utils import timezone

        if self.consumed or self.expires_at <= timezone.now():
            return False
        self.attempts += 1
        if self.attempts > getattr(settings, 'PHONE_OTP_MAX_ATTEMPTS', 5):
            self.consumed = True
            self.save(update_fields=['attempts', 'consumed'])
            return False
        if code == self.code:
            self.consumed = True
            self.save(update_fields=['attempts', 'consumed'])
            return True
        self.save(update_fields=['attempts'])
        return False

    @classmethod
    def verify_code(cls, phone_number, purpose, code):
        otp = cls.objects.filter(
            phone_number=phone_number, purpose=purpose, consumed=False
        ).first()
        return bool(otp and otp.verify(code))
