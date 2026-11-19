from django.db import models
from django.utils.text import slugify
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator, EmailValidator

from good_price.image_utils import process_uploaded_image


class Store(models.Model):
    class StoreType(models.TextChoices):
        PLATFORM = 'platform', 'Platform'
        VENDOR = 'vendor', 'Vendor'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        SUSPENDED = 'suspended', 'Suspended'
        REJECTED = 'rejected', 'Rejected'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='stores',
        help_text="The user who owns this store"
    )

    name = models.CharField(
        max_length=255,
        help_text="The name of the store"
    )

    slug = models.SlugField(
        max_length=255,
        unique=True,
        help_text="Auto-generated from name, used in URLs"
    )

    logo = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        help_text="URL to store logo image (auto-populated from uploaded logo file)"
    )

    logo_file = models.ImageField(
        upload_to='store_logos/%Y/%m/%d/',
        max_length=500,
        null=True,
        blank=True,
        verbose_name='Logo upload',
        help_text="Upload a store logo image. Its URL will be stored in the Logo URL field."
    )

    banner_image = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        help_text="URL to store banner image"
    )

    description = models.TextField(
        blank=True,
        help_text="Description of the store"
    )

    store_type = models.CharField(
        max_length=20,
        choices=StoreType.choices,
        default=StoreType.VENDOR,
        help_text="Type of store: platform (site owner) or vendor"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        help_text="Current status of the store application"
    )

    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        default=None,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Commission rate as a percentage (0-100). None means use global default."
    )

    contact_email = models.EmailField(
        validators=[EmailValidator()],
        help_text="Contact email for the store"
    )

    contact_phone = models.CharField(
        max_length=50,
        blank=True,
        help_text="Contact phone number for the store"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the store was created"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the store was last updated"
    )

    class Meta:
        db_table = 'stores'
        verbose_name = 'Store'
        verbose_name_plural = 'Stores'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.get_store_type_display()})"

    def save(self, *args, **kwargs):
        # Auto-generate slug from name if not provided
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            # Ensure slug is unique
            while Store.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        
        # Set commission_rate to 0 for platform stores (hardcoded, cannot be overridden)
        if self.store_type == self.StoreType.PLATFORM:
            self.commission_rate = 0
        
        # Set status to approved for platform stores
        if self.store_type == self.StoreType.PLATFORM:
            self.status = self.Status.APPROVED

        # If a logo file is uploaded, process and save it, then update the
        # `logo` URL field to match the uploaded file.
        if self.logo_file:
            if not getattr(self.logo_file, '_committed', False):
                self.logo_file = process_uploaded_image(self.logo_file)
            super().save(*args, **kwargs)
            logo_url = self.logo_file.url
            if self.logo != logo_url:
                self.logo = logo_url
                super().save(update_fields=['logo'])
            return

        super().save(*args, **kwargs)

    def is_platform_store(self):
        return self.store_type == self.StoreType.PLATFORM

    def is_approved(self):
        return self.status == self.Status.APPROVED

    def is_pending(self):
        return self.status == self.Status.PENDING

    def is_suspended(self):
        return self.status == self.Status.SUSPENDED

    def is_rejected(self):
        return self.status == self.Status.REJECTED
