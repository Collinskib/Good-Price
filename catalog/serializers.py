from rest_framework import serializers
from .models import Category, Product, ProductVariant, ProductImage, Review, ReviewResponse, ProductRequest
from stores.models import Store


class CategorySerializer(serializers.ModelSerializer):
    """Serializer for Category model"""
    parent = serializers.SlugRelatedField(
        queryset=Category.objects.all(),
        slug_field='slug',
        required=False,
        allow_null=True
    )
    parent_name = serializers.CharField(source='parent.name', read_only=True, allow_null=True)
    full_path = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Category
        fields = [
            'id',
            'name',
            'slug',
            'description',
            'parent',
            'parent_name',
            'full_path',
            'image',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['slug', 'full_path', 'created_at', 'updated_at']
    
    def get_full_path(self, obj):
        return obj.get_full_path()


class CategoryTreeSerializer(serializers.ModelSerializer):
    """Serializer for category tree with nested children"""
    children = serializers.SerializerMethodField()
    
    class Meta:
        model = Category
        fields = [
            'id',
            'name',
            'slug',
            'description',
            'image',
            'is_active',
            'children',
        ]
    
    def get_children(self, obj):
        return CategoryTreeSerializer(obj.get_children(), many=True).data


class ProductImageSerializer(serializers.ModelSerializer):
    """Serializer for ProductImage model"""
    
    class Meta:
        model = ProductImage
        fields = [
            'id',
            'image',
            'alt_text',
            'is_primary',
            'display_order',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']


class ProductVariantSerializer(serializers.ModelSerializer):
    """Serializer for ProductVariant model"""
    price = serializers.SerializerMethodField(read_only=True)
    wholesale_price = serializers.SerializerMethodField(read_only=True)
    in_stock = serializers.BooleanField(source='is_in_stock', read_only=True)
    
    class Meta:
        model = ProductVariant
        fields = [
            'id',
            'name',
            'sku',
            'size',
            'color',
            'material',
            'price_override',
            'price',
            'wholesale_price',
            'stock_quantity',
            'in_stock',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['price', 'wholesale_price', 'in_stock', 'created_at', 'updated_at']
    
    def get_price(self, obj):
        return obj.get_price('retail')
    
    def get_wholesale_price(self, obj):
        return obj.get_price('wholesale')


class ProductDetailSerializer(serializers.ModelSerializer):
    """Detailed serializer for Product model with nested variants and images"""
    store = serializers.SlugRelatedField(
        queryset=Store.objects.all(),
        slug_field='slug'
    )
    store_name = serializers.CharField(source='store.name', read_only=True)
    category = CategorySerializer(read_only=True)
    category_slug = serializers.SlugField(source='category.slug', read_only=True, allow_null=True)
    
    variants = ProductVariantSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    
    min_price = serializers.SerializerMethodField(read_only=True)
    max_price = serializers.SerializerMethodField(read_only=True)
    total_stock = serializers.SerializerMethodField(read_only=True)
    in_stock = serializers.BooleanField(source='is_in_stock', read_only=True)
    primary_image = serializers.SerializerMethodField(read_only=True)
    initial_buying_price = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Product
        fields = [
            'id',
            'store',
            'store_name',
            'category',
            'category_slug',
            'name',
            'slug',
            'description',
            'key_features',
            'base_price',
            'initial_buying_price',
            'retail_price',
            'wholesale_price',
            'min_price',
            'max_price',
            'stock_quantity',
            'minimum_order_quantity',
            'wholesale_minimum_quantity',
            'always_in_stock',
            'is_on_offer',
            'total_stock',
            'in_stock',
            'is_active',
            'variants',
            'images',
            'primary_image',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'slug', 'store_name', 'category_slug', 'min_price', 'max_price',
            'total_stock', 'in_stock', 'primary_image', 'created_at', 'updated_at'
        ]
    
    def get_min_price(self, obj):
        return obj.get_min_price()
    
    def get_max_price(self, obj):
        return obj.get_max_price()
    
    def get_total_stock(self, obj):
        return obj.get_total_stock()
    
    def get_primary_image(self, obj):
        primary = obj.images.filter(is_primary=True).first()
        if primary:
            return ProductImageSerializer(primary).data
        return None

    def get_initial_buying_price(self, obj):
        """Only expose the buying price to the product owner or platform admins."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        user = request.user
        if user.is_platform_admin() or obj.store.owner == user:
            return obj.initial_buying_price
        return None


class ProductListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for product listings"""
    store = serializers.SlugRelatedField(
        queryset=Store.objects.all(),
        slug_field='slug'
    )
    store_name = serializers.CharField(source='store.name', read_only=True)
    category = serializers.SlugRelatedField(
        queryset=Category.objects.all(),
        slug_field='slug',
        required=False,
        allow_null=True
    )
    min_price = serializers.SerializerMethodField(read_only=True)
    max_price = serializers.SerializerMethodField(read_only=True)
    in_stock = serializers.BooleanField(source='is_in_stock', read_only=True)
    primary_image_url = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Product
        fields = [
            'id',
            'store',
            'store_name',
            'category',
            'name',
            'slug',
            'base_price',
            'retail_price',
            'wholesale_price',
            'min_price',
            'max_price',
            'stock_quantity',
            'minimum_order_quantity',
            'wholesale_minimum_quantity',
            'always_in_stock',
            'is_on_offer',
            'in_stock',
            'is_active',
            'primary_image_url',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields
    
    def get_min_price(self, obj):
        return obj.get_min_price()
    
    def get_max_price(self, obj):
        return obj.get_max_price()
    
    def get_primary_image_url(self, obj):
        primary = obj.images.filter(is_primary=True).first()
        return primary.image if primary else None


class ProductCreateUpdateSerializer(serializers.ModelSerializer):
    """Serializer for creating/updating products"""
    store = serializers.SlugRelatedField(
        queryset=Store.objects.all(),
        slug_field='slug'
    )
    category = serializers.SlugRelatedField(
        queryset=Category.objects.all(),
        slug_field='slug',
        required=False,
        allow_null=True
    )
    retail_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
        allow_null=True
    )
    wholesale_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
        allow_null=True
    )
    
    class Meta:
        model = Product
        fields = [
            'id',
            'store',
            'category',
            'name',
            'slug',
            'description',
            'key_features',
            'base_price',
            'initial_buying_price',
            'retail_price',
            'wholesale_price',
            'stock_quantity',
            'minimum_order_quantity',
            'wholesale_minimum_quantity',
            'always_in_stock',
            'is_on_offer',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['slug', 'created_at', 'updated_at']
    
    def _sync_price_fields(self, validated_data):
        """Ensure base_price, retail_price and wholesale_price stay consistent."""
        base_price = validated_data.get('base_price')
        retail_price = validated_data.get('retail_price')
        wholesale_price = validated_data.get('wholesale_price')
        
        if retail_price is None and base_price is not None:
            validated_data['retail_price'] = base_price
        if base_price is None and retail_price is not None:
            validated_data['base_price'] = retail_price
        if wholesale_price is None:
            validated_data['wholesale_price'] = validated_data.get('base_price') or validated_data.get('retail_price')
        return validated_data
    
    def create(self, validated_data):
        validated_data = self._sync_price_fields(validated_data)
        return super().create(validated_data)
    
    def update(self, instance, validated_data):
        validated_data = self._sync_price_fields(validated_data)
        return super().update(instance, validated_data)


class ProductVariantCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating product variants"""
    
    class Meta:
        model = ProductVariant
        fields = [
            'id',
            'product',
            'name',
            'sku',
            'size',
            'color',
            'material',
            'price_override',
            'stock_quantity',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']


class ProductImageCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating product images"""
    
    class Meta:
        model = ProductImage
        fields = [
            'id',
            'product',
            'image',
            'alt_text',
            'is_primary',
            'display_order',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']


class ProductCSVImportSerializer(serializers.Serializer):
    """Serializer for CSV import validation"""
    name = serializers.CharField(max_length=255, required=True)
    description = serializers.CharField(required=False, allow_blank=True)
    category_slug = serializers.SlugField(required=False, allow_null=True)
    base_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=True)
    initial_buying_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False, allow_null=True)
    retail_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False, allow_null=True)
    wholesale_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False, allow_null=True)
    stock_quantity = serializers.IntegerField(min_value=0, required=False, default=0)
    minimum_order_quantity = serializers.IntegerField(min_value=1, required=False, default=1)
    wholesale_minimum_quantity = serializers.IntegerField(min_value=1, required=False, default=1)
    always_in_stock = serializers.BooleanField(required=False, default=False)
    is_active = serializers.BooleanField(required=False, default=True)
    sku = serializers.CharField(max_length=100, required=False, allow_blank=True)
    variant_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    variant_size = serializers.CharField(max_length=50, required=False, allow_blank=True)
    variant_color = serializers.CharField(max_length=50, required=False, allow_blank=True)
    variant_price_override = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False, allow_null=True)
    variant_stock = serializers.IntegerField(min_value=0, required=False, default=0)
    image_urls = serializers.CharField(required=False, allow_blank=True)
    
    def validate(self, data):
        """Validate CSV row data"""
        # If base_price is provided but less than 0
        if data.get('base_price') is not None and data['base_price'] < 0:
            raise serializers.ValidationError("base_price must be >= 0")
        
        # If stock_quantity is provided but less than 0
        if data.get('stock_quantity') is not None and data['stock_quantity'] < 0:
            raise serializers.ValidationError("stock_quantity must be >= 0")
        
        # Sync pricing fields for backwards compatibility
        if data.get('retail_price') is None:
            data['retail_price'] = data['base_price']
        if data.get('wholesale_price') is None:
            data['wholesale_price'] = data['base_price']
        
        return data


# ============================================================================
# Review Serializers (Stage 7)
# ============================================================================

class ReviewSerializer(serializers.ModelSerializer):
    """Serializer for Review model"""
    buyer = serializers.CharField(source='buyer.get_username', read_only=True)
    buyer_email = serializers.EmailField(source='buyer.email', read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_slug = serializers.SlugField(source='product.slug', read_only=True)
    store_name = serializers.CharField(source='product.store.name', read_only=True)
    rating_display = serializers.SerializerMethodField(read_only=True)
    can_respond = serializers.SerializerMethodField(read_only=True)
    has_responded = serializers.BooleanField(source='response.exists', read_only=True)
    
    class Meta:
        model = Review
        fields = [
            'id',
            'product',
            'product_name',
            'product_slug',
            'store_name',
            'order_item',
            'buyer',
            'buyer_email',
            'rating',
            'rating_display',
            'title',
            'comment',
            'is_approved',
            'helpful_count',
            'can_respond',
            'has_responded',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'buyer', 'buyer_email', 'product_name', 'product_slug', 
                          'store_name', 'rating_display', 'can_respond', 'has_responded', 
                          'created_at', 'updated_at']
    
    def get_rating_display(self, obj):
        """Get the display text for the rating"""
        return obj.get_rating_display()
    
    def get_can_respond(self, obj):
        """Check if current user can respond to this review"""
        user = self.context.get('request').user if self.context.get('request') else None
        if not user or not user.is_authenticated:
            return False
        return ReviewResponse.can_respond(user, obj)


class ReviewCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating reviews with verified purchase validation"""
    
    class Meta:
        model = Review
        fields = [
            'product',
            'order_item',
            'rating',
            'title',
            'comment',
        ]
        extra_kwargs = {
            'product': {'required': True},
            'rating': {'required': True},
            'comment': {'required': True},
        }
    
    def validate(self, data):
        """Validate that user has verified purchase for this product"""
        from catalog.models import Review
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        request = self.context.get('request')
        
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError("You must be logged in to submit a review.")
        
        user = request.user
        product = data.get('product')
        
        # Check if user can review this product (verified purchase)
        if product and not Review.can_review(user, product):
            raise serializers.ValidationError(
                "You can only review products that you have purchased and been delivered."
            )
        
        # Check if user has already reviewed this product
        if product and Review.has_reviewed(user, product):
            raise serializers.ValidationError(
                "You have already reviewed this product."
            )
        
        # Validate rating is between 1 and 5
        rating = data.get('rating')
        if rating and (rating < 1 or rating > 5):
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        
        return data
    
    def create(self, validated_data):
        """Create review with authenticated user as buyer"""
        from catalog.models import Review
        
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            validated_data['buyer'] = request.user
        
        return super().create(validated_data)


class ReviewResponseSerializer(serializers.ModelSerializer):
    """Serializer for ReviewResponse model"""
    responder = serializers.CharField(source='responder.get_username', read_only=True)
    review_product_name = serializers.CharField(source='review.product.name', read_only=True)
    review_rating = serializers.IntegerField(source='review.rating', read_only=True)
    review_comment = serializers.CharField(source='review.comment', read_only=True)
    
    class Meta:
        model = ReviewResponse
        fields = [
            'id',
            'review',
            'review_product_name',
            'review_rating',
            'review_comment',
            'responder',
            'response',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'review', 'review_product_name', 'review_rating', 
                          'review_comment', 'responder', 'created_at', 'updated_at']


class ReviewResponseCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating review responses"""
    
    class Meta:
        model = ReviewResponse
        fields = [
            'review',
            'response',
        ]
        extra_kwargs = {
            'review': {'required': True},
            'response': {'required': True},
        }
    
    def validate(self, data):
        """Validate that user can respond to this review"""
        from catalog.models import ReviewResponse, Review
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        request = self.context.get('request')
        
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError("You must be logged in to respond to a review.")
        
        user = request.user
        review_id = data.get('review')
        
        # Get the actual review object
        if review_id:
            try:
                review = Review.objects.get(id=review_id)
            except Review.DoesNotExist:
                raise serializers.ValidationError("Review does not exist.")
            
            if not ReviewResponse.can_respond(user, review):
                raise serializers.ValidationError(
                    "Only the store owner can respond to reviews, and only once per review."
                )
        
        return data
    
    def create(self, validated_data):
        """Create review response with authenticated user as responder"""
        from catalog.models import ReviewResponse
        
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            validated_data['responder'] = request.user
        
        return super().create(validated_data)


# ============================================================================
# Product Request Serializers
# ============================================================================

class ProductRequestCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a product request."""
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())
    category = serializers.SlugRelatedField(
        queryset=Category.objects.all(),
        slug_field='slug',
        required=False,
        allow_null=True
    )

    class Meta:
        model = ProductRequest
        fields = [
            'id', 'user', 'title', 'description', 'category',
            'status', 'admin_notes', 'created_at', 'updated_at'
        ]
        read_only_fields = ['status', 'admin_notes', 'created_at', 'updated_at']


class ProductRequestSerializer(serializers.ModelSerializer):
    """Serializer for listing/retrieving product requests."""
    user_email = serializers.EmailField(source='user.email', read_only=True)
    user_name = serializers.CharField(source='user.username', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True, allow_null=True)
    category_slug = serializers.SlugField(source='category.slug', read_only=True, allow_null=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = ProductRequest
        fields = [
            'id', 'user', 'user_email', 'user_name', 'title', 'description',
            'category', 'category_name', 'category_slug', 'status', 'status_display',
            'admin_notes', 'created_at', 'updated_at'
        ]
        read_only_fields = fields


class ProductRequestStatusUpdateSerializer(serializers.ModelSerializer):
    """Serializer for admins to update the status of a product request."""
    status = serializers.ChoiceField(choices=ProductRequest.Status.choices)

    class Meta:
        model = ProductRequest
        fields = ['status', 'admin_notes']
