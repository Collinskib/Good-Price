from datetime import timedelta
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.conf import settings
from django.core.validators import MinValueValidator, DecimalValidator

from good_price.image_utils import process_uploaded_image, make_thumbnail


class Category(models.Model):
    """
    Category model supporting nested subcategories via self-referential FK.
    """
    name = models.CharField(
        max_length=255,
        help_text="Category name"
    )
    
    slug = models.SlugField(
        max_length=255,
        unique=True,
        help_text="URL-friendly slug"
    )
    
    description = models.TextField(
        blank=True,
        help_text="Category description"
    )
    
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='subcategories',
        help_text="Parent category for nested hierarchy"
    )
    
    image = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        help_text="Category image URL (auto-populated from uploaded image file)"
    )

    image_file = models.ImageField(
        upload_to='category_images/%Y/%m/%d/',
        max_length=500,
        null=True,
        blank=True,
        verbose_name='Image upload',
        help_text="Upload a category image. Its URL will be stored in the Image URL field."
    )

    thumbnail = models.ImageField(
        upload_to='category_images/thumbs/%Y/%m/%d/',
        max_length=500,
        blank=True,
        default='',
        help_text="Auto-generated web-sized thumbnail used in category listings."
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Whether category is active and visible"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the category was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the category was last updated"
    )
    
    class Meta:
        db_table = 'catalog_categories'
        verbose_name = 'Category'
        verbose_name_plural = 'Categories'
        ordering = ['name']
    
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        # Auto-generate slug from name if not provided
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug

        # If an image file is uploaded, process and save it, then update the
        # `image` URL field to match the uploaded file.
        if self.image_file:
            if not getattr(self.image_file, '_committed', False):
                self.image_file = process_uploaded_image(self.image_file)
                thumb = make_thumbnail(self.image_file)
                if thumb:
                    self.thumbnail = thumb
            super().save(*args, **kwargs)
            image_url = self.image_file.url
            if self.image != image_url:
                self.image = image_url
                super().save(update_fields=['image'])
            return

        super().save(*args, **kwargs)
    
    def get_full_path(self):
        """Get the full category path including all ancestors"""
        path = []
        category = self
        while category:
            path.insert(0, category.name)
            category = category.parent
        return ' > '.join(path)
    
    def get_children(self):
        """Get direct children categories"""
        return self.subcategories.all()
    
    def get_all_descendants(self):
        """Get all descendant categories recursively"""
        descendants = []
        for child in self.subcategories.all():
            descendants.append(child)
            descendants.extend(child.get_all_descendants())
        return descendants


class Product(models.Model):
    """
    Product model - every product belongs to exactly one Store.
    """
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='products',
        help_text="Store that owns this product"
    )
    
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products',
        help_text="Product category"
    )
    
    name = models.CharField(
        max_length=255,
        help_text="Product name"
    )
    
    slug = models.SlugField(
        max_length=255,
        help_text="URL-friendly slug (unique per store)"
    )
    
    description = models.TextField(
        blank=True,
        help_text="Product description"
    )
    
    key_features = models.JSONField(
        default=list,
        blank=True,
        help_text="List of key product features (e.g. ['Waterproof', '1-year warranty'])"
    )
    
    base_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0), DecimalValidator(10, 2)],
        help_text="Base/retail price of the product (kept in sync with retail_price for backwards compatibility)"
    )

    initial_buying_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), DecimalValidator(10, 2)],
        help_text="Initial buying/cost price per unit — used by the product uploader for profit tracking"
    )

    retail_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), DecimalValidator(10, 2)],
        help_text="Retail price per unit"
    )

    wholesale_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), DecimalValidator(10, 2)],
        help_text="Wholesale price per unit"
    )
    
    stock_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Total stock quantity across all variants"
    )

    minimum_order_quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Minimum quantity a customer must order (legacy, use wholesale_minimum_quantity for wholesale)"
    )

    wholesale_minimum_quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Minimum quantity required for a wholesale order"
    )

    always_in_stock = models.BooleanField(
        default=False,
        help_text="When enabled, the product is treated as unlimited and stock quantity is ignored"
    )

    is_on_offer = models.BooleanField(
        default=False,
        help_text="Mark this product as being on offer so it appears in the dashboard offers carousel"
    )
    
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Whether product is active and visible"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the product was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the product was last updated"
    )
    
    class Meta:
        db_table = 'catalog_products'
        verbose_name = 'Product'
        verbose_name_plural = 'Products'
        ordering = ['-created_at']
        # Unique slug within a store
        unique_together = [['store', 'slug']]
    
    def __str__(self):
        return f"{self.name} ({self.store.name})"
    
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.retail_price is None and self.base_price is None:
            raise ValidationError(
                {'retail_price': 'A retail price is required.'}
            )
    
    def save(self, *args, **kwargs):
        # Auto-generate slug from name if not provided
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            # Ensure slug is unique within the store
            while Product.objects.filter(
                store=self.store, 
                slug=slug
            ).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        
        # Sync retail/wholesale pricing fields for backwards compatibility.
        # retail_price is the canonical retail value; base_price mirrors it.
        if self.retail_price is None:
            self.retail_price = self.base_price
        self.base_price = self.retail_price
        if self.wholesale_price is None:
            self.wholesale_price = self.base_price
        
        super().save(*args, **kwargs)
    
    def get_price(self, purchase_type='retail'):
        """Get the unit price for the given purchase type."""
        if purchase_type == 'wholesale':
            if self.wholesale_price is not None:
                return self.wholesale_price
            if self.retail_price is not None:
                return self.retail_price
            return self.base_price
        return self.retail_price if self.retail_price is not None else self.base_price
    
    def get_min_order_quantity(self, purchase_type='wholesale'):
        """Effective minimum quantity per order line. The site-wide floor is
        settings.MINIMUM_ORDER_QUANTITY for wholesale; a product may require
        more but never less."""
        if purchase_type == 'wholesale':
            return max(
                self.wholesale_minimum_quantity or 1,
                getattr(settings, 'MINIMUM_ORDER_QUANTITY', 1),
            )
        return 1

    def get_available_stock(self):
        """Get available stock for checkout/cart. Returns None if unlimited."""
        if self.always_in_stock:
            return None
        return self.stock_quantity

    def is_in_stock(self):
        """Check if product has stock available"""
        if self.always_in_stock:
            return True
        if self.stock_quantity > 0:
            return True
        if 'variants' in getattr(self, '_prefetched_objects_cache', {}):
            return any(variant.stock_quantity > 0 for variant in self.variants.all())
        return self.variants.filter(stock_quantity__gt=0).exists()

    @property
    def is_new(self):
        """Return True if the product was created within the last 7 days."""
        return self.created_at >= timezone.now() - timedelta(days=7)
    
    def get_total_stock(self):
        """Get total stock including all variants. Returns None if unlimited."""
        if self.always_in_stock:
            return None
        variant_stock = sum(v.stock_quantity for v in self.variants.all())
        return self.stock_quantity + variant_stock
    
    def get_min_price(self):
        """Get minimum price across retail, wholesale and all variants"""
        prices = [self.retail_price if self.retail_price is not None else self.base_price]
        if self.wholesale_price is not None:
            prices.append(self.wholesale_price)
        variants = list(self.variants.all())
        if variants:
            prices.extend([v.price_override for v in variants if v.price_override is not None])
        return min(prices)
    
    def get_max_price(self):
        """Get maximum price across retail, wholesale and all variants"""
        prices = [self.retail_price if self.retail_price is not None else self.base_price]
        if self.wholesale_price is not None:
            prices.append(self.wholesale_price)
        variants = list(self.variants.all())
        if variants:
            prices.extend([v.price_override for v in variants if v.price_override is not None])
        return max(prices)

    def get_primary_image_url(self):
        """Return the primary/first product image URL, or an empty string."""
        image = self.images.first()
        if not image:
            return ''
        if image.image:
            return image.image
        if image.image_file:
            return image.image_file.url
        return ''


class ProductVariant(models.Model):
    """
    ProductVariant model for size/color/etc combinations.
    Each variant has its own price override and stock count.
    """
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='variants',
        help_text="Parent product"
    )
    
    name = models.CharField(
        max_length=255,
        help_text="Variant name (e.g., 'Large, Red')"
    )
    
    sku = models.CharField(
        max_length=100,
        unique=True,
        help_text="Stock Keeping Unit - unique identifier"
    )
    
    # Attribute fields (can be extended with a more flexible system later)
    size = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Size variant (e.g., 'L', 'XL')"
    )
    
    color = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Color variant (e.g., 'Red', 'Blue')"
    )
    
    material = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Material variant"
    )
    
    price_override = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), DecimalValidator(10, 2)],
        help_text="Price override for this variant (uses base_price if null)"
    )
    
    stock_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Stock quantity for this variant"
    )
    
    is_active = models.BooleanField(
        default=True,
        help_text="Whether variant is active"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the variant was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the variant was last updated"
    )
    
    class Meta:
        db_table = 'catalog_product_variants'
        verbose_name = 'Product Variant'
        verbose_name_plural = 'Product Variants'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.product.name} - {self.name}"
    
    def get_price(self, purchase_type='retail'):
        """Get the actual price (override or product price) for a purchase type."""
        if purchase_type == 'wholesale':
            return self.get_wholesale_price()
        return self.get_retail_price()
    
    def get_retail_price(self):
        """Get the retail price for this variant."""
        return self.price_override if self.price_override is not None else self.product.get_price('retail')
    
    def get_wholesale_price(self):
        """Get the wholesale price for this variant."""
        if self.price_override is not None:
            return self.price_override
        product = self.product
        if product.wholesale_price is not None:
            return product.wholesale_price
        if product.retail_price is not None:
            return product.retail_price
        return product.base_price

    def get_available_stock(self):
        """Get available stock for checkout/cart. Returns None if unlimited."""
        if self.product.always_in_stock:
            return None
        return self.stock_quantity
    
    def is_in_stock(self):
        return self.product.always_in_stock or self.stock_quantity > 0


class ProductImage(models.Model):
    """
    ProductImage model - multiple images per product, one marked as primary.
    """
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='images',
        help_text="Parent product"
    )
    
    image = models.URLField(
        max_length=500,
        blank=True,
        default='',
        help_text="Image URL (auto-generated from uploaded image or can be set manually)"
    )

    image_file = models.ImageField(
        upload_to='product_images/%Y/%m/%d/',
        max_length=500,
        blank=True,
        default='',
        verbose_name='Image upload',
        help_text="Upload an image file. Its URL will be stored in the Image URL field."
    )

    thumbnail = models.ImageField(
        upload_to='product_images/thumbs/%Y/%m/%d/',
        max_length=500,
        blank=True,
        default='',
        help_text="Auto-generated web-sized thumbnail used in listings."
    )

    alt_text = models.CharField(
        max_length=255,
        blank=True,
        help_text="Alternative text for accessibility"
    )
    
    is_primary = models.BooleanField(
        default=False,
        help_text="Whether this is the primary image"
    )
    
    display_order = models.PositiveIntegerField(
        default=0,
        help_text="Display order (lower numbers first)"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the image was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the image was last updated"
    )
    
    class Meta:
        db_table = 'catalog_product_images'
        verbose_name = 'Product Image'
        verbose_name_plural = 'Product Images'
        ordering = ['display_order', '-created_at']
    
    def __str__(self):
        return f"Image for {self.product.name}"

    @property
    def display_url(self):
        """Web-sized image URL — the generated thumbnail when available,
        otherwise the full image. Use everywhere images render on pages."""
        if self.thumbnail:
            return self.thumbnail.url
        if self.image:
            return self.image
        if self.image_file:
            return self.image_file.url
        return ''

    def save(self, *args, **kwargs):
        # If this is being set as primary, unset others
        if self.is_primary:
            ProductImage.objects.filter(
                product=self.product
            ).exclude(pk=self.pk).update(is_primary=False)

        # If an image file is uploaded, process and save it, then update the
        # `image` URL field to match the uploaded file.
        if self.image_file:
            if not getattr(self.image_file, '_committed', False):
                self.image_file = process_uploaded_image(self.image_file)
                thumb = make_thumbnail(self.image_file)
                if thumb:
                    self.thumbnail = thumb
            super().save(*args, **kwargs)
            image_url = self.image_file.url
            if self.image != image_url:
                self.image = image_url
                super().save(update_fields=['image'])
            return

        super().save(*args, **kwargs)


# ============================================================================
# Review Models (Stage 7)
# ============================================================================

class Review(models.Model):
    """
    Review model - buyers can review products they've purchased.
    A buyer can only review a product if they have a DELIVERED OrderItem for it.
    """
    class Rating(models.IntegerChoices):
        ONE = 1, '1 - Poor'
        TWO = 2, '2 - Fair'
        THREE = 3, '3 - Average'
        FOUR = 4, '4 - Good'
        FIVE = 5, '5 - Excellent'
    
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='reviews',
        help_text="Product being reviewed"
    )
    
    order_item = models.ForeignKey(
        'orders.OrderItem',
        on_delete=models.CASCADE,
        related_name='reviews',
        help_text="Order item that proves verified purchase",
        null=True,
        blank=True
    )
    
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews',
        help_text="User who wrote the review"
    )
    
    rating = models.PositiveSmallIntegerField(
        choices=Rating.choices,
        help_text="Rating from 1 to 5"
    )
    
    title = models.CharField(
        max_length=255,
        blank=True,
        help_text="Review title"
    )
    
    comment = models.TextField(
        help_text="Review text"
    )
    
    is_approved = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Whether the review is approved and visible"
    )
    
    helpful_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of users who found this review helpful"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the review was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the review was last updated"
    )
    
    class Meta:
        db_table = 'catalog_reviews'
        verbose_name = 'Review'
        verbose_name_plural = 'Reviews'
        ordering = ['-created_at']
        # One review per product per buyer (prevents duplicate reviews)
        unique_together = [['product', 'buyer']]
    
    def __str__(self):
        return f"{self.rating} star review for {self.product.name} by {self.buyer}"
    
    def get_rating_display(self):
        """Get the display text for the rating"""
        return self.Rating(self.rating).label
    
    @classmethod
    def can_review(cls, user, product):
        """
        Check if a user can review a product (verified purchase).
        Returns True if user has a DELIVERED OrderItem for this product.
        """
        from orders.models import OrderItem
        return OrderItem.objects.filter(
            product=product,
            order__user=user,
            status=OrderItem.Status.DELIVERED
        ).exists()
    
    @classmethod
    def has_reviewed(cls, user, product):
        """
        Check if a user has already reviewed a product.
        """
        return cls.objects.filter(
            product=product,
            buyer=user
        ).exists()
    
    @property
    def average_rating(self):
        """Get the average rating for this product (cached from annotations)"""
        # This will be set via annotation when querying
        return getattr(self, '_average_rating', None)


class ReviewResponse(models.Model):
    """
    Store owner response to a review.
    Each store owner can respond once per review.
    """
    review = models.OneToOneField(
        Review,
        on_delete=models.CASCADE,
        related_name='response',
        help_text="The review being responded to"
    )
    
    responder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='review_responses',
        help_text="Store owner who wrote the response"
    )
    
    response = models.TextField(
        help_text="Store owner's response to the review"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the response was created"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the response was last updated"
    )
    
    class Meta:
        db_table = 'catalog_review_responses'
        verbose_name = 'Review Response'
        verbose_name_plural = 'Review Responses'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Response to review {self.review.id} by {self.responder}"
    
    @classmethod
    def can_respond(cls, user, review):
        """
        Check if a user can respond to a review.
        Only the store owner can respond, and only once.
        """
        # User must be the store owner
        if review.product.store.owner != user:
            return False
        # Check if response already exists
        return not cls.objects.filter(review=review).exists()


class ProductRequest(models.Model):
    """
    ProductRequest model - buyers can request products that are not in the catalog.
    Platform admins can review, approve, or decline these requests.
    """
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        DECLINED = 'declined', 'Declined'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='product_requests',
        help_text="User who requested the product"
    )

    title = models.CharField(
        max_length=255,
        help_text="Name of the requested product"
    )

    description = models.TextField(
        blank=True,
        help_text="Detailed description of the requested product"
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='product_requests',
        help_text="Suggested category for the requested product"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        help_text="Status of the request"
    )

    admin_notes = models.TextField(
        blank=True,
        help_text="Notes from the admin reviewing the request"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="When the request was created"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="When the request was last updated"
    )

    class Meta:
        db_table = 'catalog_product_requests'
        verbose_name = 'Product Request'
        verbose_name_plural = 'Product Requests'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} by {self.user.email}"


class PromoBanner(models.Model):
    """
    Promo banner slides for the homepage hero carousel.
    """
    title = models.CharField(
        max_length=200,
        help_text="Main headline text"
    )

    title_accent = models.CharField(
        max_length=200,
        blank=True,
        help_text="Word(s) to highlight in the accent color"
    )

    subtitle = models.CharField(
        max_length=300,
        blank=True,
        help_text="Sub-headline shown below the title"
    )

    cta_text = models.CharField(
        max_length=50,
        default="Shop Now",
        help_text="Call-to-action button text"
    )

    cta_link = models.CharField(
        max_length=200,
        default="/",
        help_text="Internal URL or path for the CTA button"
    )

    image = models.ImageField(
        upload_to='banners/',
        help_text="Banner image (recommended 1600x600)"
    )

    bg_color = models.CharField(
        max_length=20,
        default="#FBE6D1",
        help_text="Background color for the banner text side"
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Whether the banner is visible in the carousel"
    )

    order = models.PositiveIntegerField(
        default=0,
        help_text="Sort order (lower values appear first)"
    )

    class Meta:
        db_table = 'catalog_promo_banners'
        verbose_name = "Promo Banner"
        verbose_name_plural = "Promo Banners"
        ordering = ['order']

    def __str__(self):
        return self.title
