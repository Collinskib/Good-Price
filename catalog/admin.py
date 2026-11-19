import json
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.forms.models import modelform_factory
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import Category, Product, ProductImage, ProductRequest, ProductVariant, PromoBanner
from stores.models import Store


class ProductJSONImportForm(forms.Form):
    json_file = forms.FileField(
        label='JSON file',
        required=False,
        widget=forms.FileInput(attrs={'accept': '.json,application/json'})
    )
    json_text = forms.CharField(
        label='Or paste JSON here',
        required=False,
        widget=forms.Textarea(attrs={'rows': 12, 'class': 'vLargeTextField', 'placeholder': 'Paste product JSON here...'})
    )

    def clean(self):
        cleaned_data = super().clean()
        has_file = bool(cleaned_data.get('json_file'))
        has_text = bool(cleaned_data.get('json_text') and cleaned_data['json_text'].strip())
        if not has_file and not has_text:
            raise forms.ValidationError('Please upload a JSON file or paste JSON text.')
        return cleaned_data


class ProductImageInline(admin.TabularInline):
    """Inline editor for product images with a live thumbnail preview."""
    model = ProductImage
    extra = 1
    fields = ['image_preview', 'image_file', 'image', 'alt_text', 'is_primary', 'display_order']
    readonly_fields = ['image_preview', 'image']
    show_change_link = True

    def image_preview(self, obj):
        url = ''
        if obj.pk:
            url = obj.image or (obj.image_file.url if obj.image_file else '')
        if url:
            return format_html(
                '<img src="{}" style="max-height: 80px; max-width: 120px; border-radius: 4px; border: 1px solid #d1d5db;" alt="{}" />',
                url,
                obj.alt_text or obj.product.name
            )
        return '(No image)'
    image_preview.short_description = 'Preview'


class ProductVariantInline(admin.TabularInline):
    """Inline editor for product variants (size, color, price, stock)."""
    model = ProductVariant
    extra = 0
    fields = ['name', 'sku', 'size', 'color', 'material', 'price_override', 'stock_quantity', 'is_active']


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'parent', 'is_active', 'created_at']
    list_filter = ['is_active', 'parent', 'created_at']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}
    fieldsets = [
        (None, {'fields': ['name', 'slug', 'parent', 'description', 'image_file', 'image', 'is_active']}),
        ('Timestamps', {'fields': ['created_at', 'updated_at'], 'classes': ['collapse']}),
    ]
    readonly_fields = ['created_at', 'updated_at', 'image']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Full-featured backend product table with inline editing and JSON import/export."""
    list_display = [
        'name',
        'primary_image_tag',
        'remove_bg_button',
        'store',
        'category',
        'description',
        'wholesale_price',
        'initial_buying_price',
        'stock_quantity',
        'wholesale_minimum_quantity',
        'always_in_stock',
        'is_on_offer',
        'is_active',
        'created_at',
    ]
    list_editable = [
        'category',
        'description',
        'wholesale_price',
        'initial_buying_price',
        'stock_quantity',
        'wholesale_minimum_quantity',
        'always_in_stock',
        'is_on_offer',
        'is_active',
    ]
    list_display_links = ['name']
    list_filter = ['store', 'category', 'is_on_offer', 'is_active', 'always_in_stock', 'created_at']
    search_fields = ['name', 'slug', 'description', 'store__name', 'category__name']
    autocomplete_fields = ['store', 'category']
    prepopulated_fields = {'slug': ('name',)}
    save_as = True
    save_on_top = True
    list_per_page = 25
    show_full_result_count = True
    change_list_template = 'admin/catalog/product/change_list.html'
    actions = ['delete_selected', 'export_products_as_json']
    fieldsets = [
        (None, {'fields': ['store', 'category', 'name', 'slug', 'description']}),
        ('Pricing & Stock', {'fields': ['retail_price', 'initial_buying_price', 'wholesale_price', 'stock_quantity', 'wholesale_minimum_quantity', 'always_in_stock', 'is_on_offer', 'is_active']}),
        ('Timestamps', {'fields': ['created_at', 'updated_at'], 'classes': ['collapse']}),
    ]
    readonly_fields = ['created_at', 'updated_at']
    inlines = [ProductImageInline, ProductVariantInline]

    def get_urls(self):
        urls = super().get_urls()
        my_urls = [
            path('import-json/', self.admin_site.admin_view(self.import_json_view), name='catalog_product_import_json'),
            path('import-json/confirm/', self.admin_site.admin_view(self.import_json_confirm_view), name='catalog_product_import_json_confirm'),
            path('<int:product_id>/remove-bg/', self.admin_site.admin_view(self.remove_bg_view), name='catalog_product_remove_bg'),
        ]
        return my_urls + urls

    def get_changelist_form(self, request, **kwargs):
        return modelform_factory(
            Product,
            fields=self.list_editable,
            widgets={
                'description': forms.TextInput(attrs={'style': 'min-width: 180px; width: 100%;'}),
            },
        )

    def primary_image_tag(self, obj):
        primary = obj.images.filter(is_primary=True).first() or obj.images.first()
        if not primary:
            return '-'
        url = primary.image or (primary.image_file.url if primary.image_file else '')
        if url:
            return format_html(
                '<img src="{}" style="max-height: 60px; max-width: 90px; border-radius: 4px; border: 1px solid #d1d5db;" alt="{}" />',
                url,
                primary.alt_text or obj.name
            )
        return '-'
    primary_image_tag.short_description = 'Image'

    def remove_bg_button(self, obj):
        if not obj.images.exclude(image_file='', image='').exists():
            return '-'
        url = reverse('admin:catalog_product_remove_bg', args=[obj.pk])
        return format_html(
            '<a class="button" style="white-space: nowrap;" href="{}" '
            'onclick="return confirm(\'Remove the background from ALL images of {}? The processed versions replace the current images.\');">'
            'Remove BG</a>',
            url,
            obj.name.replace("'", "\\'")
        )
    remove_bg_button.short_description = 'BG'

    def remove_bg_view(self, request, product_id):
        from PIL import Image as PILImage

        from good_price.image_utils import fetch_remote_image, make_thumbnail, remove_background

        product = get_object_or_404(Product, pk=product_id)
        images = list(product.images.exclude(image_file='', image=''))

        if not images:
            self.message_user(request, 'This product has no images to process.', messages.WARNING)
        else:
            processed = skipped = failed = 0
            for image in images:
                # CSV-imported products keep only a remote `image` URL — fetch
                # it so it can be processed and re-hosted as an uploaded file.
                source = image.image_file or fetch_remote_image(image.image)
                if source is None:
                    failed += 1
                    continue

                # Skip images that already have real transparency — they are
                # already cut out and reprocessing would just waste CPU.
                try:
                    with PILImage.open(source) as pil_img:
                        if 'A' in pil_img.getbands() and pil_img.getextrema()[-1][0] < 250:
                            skipped += 1
                            continue
                except Exception:
                    pass

                result = remove_background(source)
                if not result:
                    failed += 1
                    continue
                image.image_file.save(result.name, result, save=False)
                thumb = make_thumbnail(image.image_file)
                if thumb:
                    image.thumbnail.save(thumb.name, thumb, save=False)
                image.save()
                processed += 1

            if processed:
                note = f'Removed the background from {processed} image(s) of "{product.name}".'
                if skipped:
                    note += f' {skipped} already transparent, skipped.'
                if failed:
                    note += f' {failed} failed — check the server logs.'
                self.message_user(request, note, messages.SUCCESS if not failed else messages.WARNING)
            elif failed:
                self.message_user(request, 'Background removal failed — check the server logs.', messages.ERROR)
            else:
                self.message_user(request, f'All images of "{product.name}" are already transparent.', messages.INFO)

        referer = request.META.get('HTTP_REFERER')
        if referer:
            return HttpResponseRedirect(referer)
        return redirect('admin:catalog_product_changelist')

    # ------------------------------------------------------------------
    # JSON export
    # ------------------------------------------------------------------
    @admin.action(description='Download selected products as JSON')
    def export_products_as_json(self, request, queryset):
        data = {
            'version': '1.0',
            'generated_at': timezone.now().isoformat(),
            'products': [self._product_to_dict(p) for p in queryset],
        }
        response = JsonResponse(data, json_dumps_params={'indent': 2})
        response['Content-Disposition'] = 'attachment; filename="products.json"'
        return response

    def _product_to_dict(self, product):
        return {
            'id': product.id,
            'store': product.store.slug,
            'category': product.category.slug if product.category else None,
            'name': product.name,
            'slug': product.slug,
            'description': product.description,
            'key_features': product.key_features,
            'base_price': str(product.base_price) if product.base_price is not None else None,
            'initial_buying_price': str(product.initial_buying_price) if product.initial_buying_price is not None else None,
            'retail_price': str(product.retail_price) if product.retail_price is not None else None,
            'wholesale_price': str(product.wholesale_price) if product.wholesale_price is not None else None,
            'stock_quantity': product.stock_quantity,
            'minimum_order_quantity': product.minimum_order_quantity,
            'wholesale_minimum_quantity': product.wholesale_minimum_quantity,
            'always_in_stock': product.always_in_stock,
            'is_on_offer': product.is_on_offer,
            'is_active': product.is_active,
            'variants': [
                {
                    'name': v.name,
                    'sku': v.sku,
                    'size': v.size,
                    'color': v.color,
                    'material': v.material,
                    'price_override': str(v.price_override) if v.price_override is not None else None,
                    'stock_quantity': v.stock_quantity,
                    'is_active': v.is_active,
                }
                for v in product.variants.all()
            ],
            'images': [
                {
                    'image': i.image,
                    'alt_text': i.alt_text,
                    'is_primary': i.is_primary,
                    'display_order': i.display_order,
                }
                for i in product.images.all()
            ],
        }

    # ------------------------------------------------------------------
    # JSON import
    # ------------------------------------------------------------------
    def import_json_view(self, request):
        if request.method == 'POST':
            form = ProductJSONImportForm(request.POST, request.FILES)
            if form.is_valid():
                try:
                    if request.FILES.get('json_file'):
                        raw = request.FILES['json_file'].read().decode('utf-8')
                    else:
                        raw = form.cleaned_data['json_text'].strip()
                    if not raw:
                        raise ValueError('No JSON data provided.')
                    payload = json.loads(raw)
                    if isinstance(payload, dict):
                        products = payload.get('products', [])
                    elif isinstance(payload, list):
                        products = payload
                    else:
                        raise ValueError('JSON must be an object with a "products" key or a list of products.')
                    if not isinstance(products, list):
                        raise ValueError('"products" must be a list.')
                    request.session['product_import_data'] = products
                    return redirect('admin:catalog_product_import_json_confirm')
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as e:
                    self.message_user(request, f'Invalid JSON: {e}', messages.ERROR)
            else:
                self.message_user(request, 'Please upload a JSON file or paste JSON text.', messages.ERROR)
        else:
            form = ProductJSONImportForm()
        context = dict(self.admin_site.each_context(request), form=form, title='Import Products from JSON')
        return render(request, 'admin/catalog/product/import_json_form.html', context)

    def import_json_confirm_view(self, request):
        products_data = request.session.get('product_import_data')
        if not products_data:
            self.message_user(request, 'No import data found. Please upload a JSON file first.', messages.WARNING)
            return redirect('admin:catalog_product_import_json')
        if request.method == 'POST' and 'confirm' in request.POST:
            return self._process_json_import(request, products_data)
        rows, has_errors = self._prepare_confirmation_rows(products_data)
        context = dict(
            self.admin_site.each_context(request),
            rows=rows,
            has_errors=has_errors,
            title='Confirm JSON Import',
        )
        return render(request, 'admin/catalog/product/import_json_confirm.html', context)

    def _process_json_import(self, request, products_data):
        created = 0
        updated = 0
        errors = []
        try:
            with transaction.atomic():
                for data in products_data:
                    try:
                        product, is_new, _ = self._apply_product_data(data, commit=True)
                        self._apply_variants(data, product, is_new)
                        self._apply_images(data, product, is_new)
                        if is_new:
                            created += 1
                        else:
                            updated += 1
                    except Exception as e:
                        errors.append(f'{data.get("name", "Unnamed")}: {e}')
                        raise ValueError('Import aborted due to errors')
        except ValueError:
            pass
        if errors:
            self.message_user(request, f'Import failed. {len(errors)} error(s): {"; ".join(errors[:5])}', messages.ERROR)
        else:
            self.message_user(request, f'Successfully created {created} and updated {updated} products.', messages.SUCCESS)
        request.session.pop('product_import_data', None)
        return redirect('admin:catalog_product_changelist')

    def _prepare_confirmation_rows(self, products_data):
        rows = []
        has_errors = False
        for data in products_data:
            row = {
                'is_new': False,
                'name': data.get('name', 'Unnamed'),
                'store': '',
                'category': '',
                'changes': [],
                'variants_action': '',
                'images_action': '',
                'errors': [],
            }
            try:
                product, is_new, changes = self._apply_product_data(data, commit=False)
                row['is_new'] = is_new
                row['name'] = product.name or row['name']
                if product.store_id:
                    row['store'] = product.store.name
                else:
                    store = self._resolve_store(data.get('store'))
                    row['store'] = store.name if store else '-'
                if product.category_id:
                    row['category'] = product.category.name
                elif data.get('category'):
                    cat = self._resolve_category(data['category'])
                    row['category'] = cat.name if cat else '-'
                else:
                    row['category'] = '-'
                row['changes'] = changes

                variants = data.get('variants', [])
                images = data.get('images', [])
                if is_new:
                    row['variants_action'] = f'Create {len(variants)} variant(s)' if variants else 'No variants'
                    row['images_action'] = f'Create {len(images)} image(s)' if images else 'No images'
                else:
                    if data.get('replace_variants'):
                        row['variants_action'] = f'Replace with {len(variants)} variant(s)' if variants else 'Replace with 0 variants'
                    else:
                        row['variants_action'] = 'Keep existing variants'
                    if data.get('replace_images'):
                        row['images_action'] = f'Replace with {len(images)} image(s)' if images else 'Replace with 0 images'
                    else:
                        row['images_action'] = 'Keep existing images'

                row['errors'].extend(self._validate_variants(data, product))
                row['errors'].extend(self._validate_images(data, product))
            except (ValueError, TypeError) as e:
                row['errors'].append(str(e))
            except Exception as e:
                row['errors'].append(f'Unexpected error: {e}')
            if row['errors']:
                has_errors = True
            rows.append(row)
        return rows, has_errors

    # ------------------------------------------------------------------
    # Import helpers
    # ------------------------------------------------------------------
    def _match_product(self, data):
        product_id = data.get('id')
        store_slug = self._get_slug(data.get('store'))
        slug = data.get('slug')
        if product_id:
            try:
                return Product.objects.get(pk=product_id)
            except Product.DoesNotExist:
                pass
        if store_slug and slug:
            try:
                return Product.objects.get(store__slug=store_slug, slug=slug)
            except Product.DoesNotExist:
                pass
        return None

    def _resolve_store(self, value):
        slug = self._get_slug(value)
        if not slug:
            return None
        try:
            return Store.objects.get(slug=slug)
        except Store.DoesNotExist:
            raise ValueError(f'Store with slug "{slug}" not found')

    def _resolve_category(self, value):
        slug = self._get_slug(value)
        if not slug:
            return None
        try:
            return Category.objects.get(slug=slug)
        except Category.DoesNotExist:
            raise ValueError(f'Category with slug "{slug}" not found')

    def _get_slug(self, value):
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            return value.get('slug')
        return None

    def _coerce_decimal(self, value):
        if value is None or value == '':
            return None
        if isinstance(value, Decimal):
            return value
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError(f'Invalid decimal value: {value}')

    def _apply_product_data(self, data, commit=True):
        product = self._match_product(data)
        is_new = product is None

        if product is None:
            store = self._resolve_store(data.get('store'))
            if not store:
                raise ValueError('Store not found or not specified')
            product = Product(store=store)

        old_values = {}
        if not is_new:
            old_values = {
                'name': product.name,
                'category': product.category,
                'description': product.description,
                'key_features': product.key_features,
                'initial_buying_price': product.initial_buying_price,
                'retail_price': product.retail_price,
                'wholesale_price': product.wholesale_price,
                'stock_quantity': product.stock_quantity,
                'minimum_order_quantity': product.minimum_order_quantity,
                'wholesale_minimum_quantity': product.wholesale_minimum_quantity,
                'always_in_stock': product.always_in_stock,
                'is_on_offer': product.is_on_offer,
                'is_active': product.is_active,
            }
            if old_values['category']:
                old_values['category'] = old_values['category'].name

        if 'name' in data:
            product.name = data['name']

        if 'category' in data:
            product.category = self._resolve_category(data['category'])

        if 'description' in data:
            product.description = data['description']

        if 'key_features' in data:
            product.key_features = data['key_features'] if isinstance(data['key_features'], list) else []

        retail = data.get('retail_price') if 'retail_price' in data else None
        base = data.get('base_price') if 'base_price' in data else None
        if retail is not None:
            product.retail_price = self._coerce_decimal(retail)
        elif base is not None:
            product.retail_price = self._coerce_decimal(base)

        if 'initial_buying_price' in data:
            product.initial_buying_price = self._coerce_decimal(data['initial_buying_price'])
        if 'wholesale_price' in data:
            product.wholesale_price = self._coerce_decimal(data['wholesale_price'])

        for field in ['stock_quantity', 'minimum_order_quantity', 'wholesale_minimum_quantity']:
            if field in data:
                try:
                    setattr(product, field, int(data[field]))
                except (ValueError, TypeError):
                    raise ValueError(f'Invalid integer for {field}: {data[field]}')

        for field in ['always_in_stock', 'is_on_offer', 'is_active']:
            if field in data:
                setattr(product, field, bool(data[field]))

        if 'slug' in data and (is_new or not product.slug):
            product.slug = data['slug']

        if is_new and product.retail_price is None:
            raise ValueError('New products require retail_price or base_price')

        if commit:
            product.save()

        new_values = {
            'name': product.name,
            'category': product.category.name if product.category else None,
            'description': product.description,
            'key_features': product.key_features,
            'initial_buying_price': product.initial_buying_price,
            'retail_price': product.retail_price,
            'wholesale_price': product.wholesale_price,
            'stock_quantity': product.stock_quantity,
            'minimum_order_quantity': product.minimum_order_quantity,
            'wholesale_minimum_quantity': product.wholesale_minimum_quantity,
            'always_in_stock': product.always_in_stock,
            'is_on_offer': product.is_on_offer,
            'is_active': product.is_active,
        }
        changes = []
        for field, new in new_values.items():
            old = old_values.get(field)
            if old != new:
                changes.append({'field': field, 'old': old, 'new': new})

        return product, is_new, changes

    def _validate_variants(self, data, product):
        errors = []
        variants = data.get('variants', [])
        if not variants:
            return errors
        if not data.get('replace_variants') and product.pk:
            return errors

        skus = [v.get('sku') for v in variants if v.get('sku')]
        if len(skus) != len(set(skus)):
            errors.append('Duplicate SKUs in variant list')

        duplicates = ProductVariant.objects.filter(sku__in=skus)
        if product.pk:
            duplicates = duplicates.exclude(product=product)
        if duplicates.exists():
            existing = ', '.join(duplicates.values_list('sku', flat=True)[:5])
            errors.append(f'SKU(s) already in use: {existing}')

        for v in variants:
            if not v.get('name') or not v.get('sku'):
                errors.append('Each variant requires a name and a sku')
        return errors

    def _apply_variants(self, data, product, is_new):
        variants = data.get('variants', [])
        if not variants:
            return
        if not is_new and not data.get('replace_variants'):
            return
        if not is_new:
            product.variants.all().delete()
        for v_data in variants:
            v = ProductVariant(product=product)
            for field in ['name', 'sku', 'size', 'color', 'material']:
                if field in v_data:
                    setattr(v, field, v_data[field] or '')
            if 'price_override' in v_data and v_data['price_override'] is not None:
                v.price_override = self._coerce_decimal(v_data['price_override'])
            if 'stock_quantity' in v_data:
                try:
                    v.stock_quantity = int(v_data['stock_quantity'])
                except (ValueError, TypeError):
                    v.stock_quantity = 0
            if 'is_active' in v_data:
                v.is_active = bool(v_data['is_active'])
            v.save()

    def _validate_images(self, data, product):
        errors = []
        images = data.get('images', [])
        if not images:
            return errors
        if not data.get('replace_images') and product.pk:
            return errors
        for i, img in enumerate(images):
            if not img.get('image'):
                errors.append(f'Image {i + 1} is missing a URL')
        return errors

    def _apply_images(self, data, product, is_new):
        images = data.get('images', [])
        if not images:
            return
        if not is_new and not data.get('replace_images'):
            return
        if not is_new:
            product.images.all().delete()
        for i_data in images:
            if not i_data.get('image'):
                continue
            image = ProductImage(product=product)
            for field in ['image', 'alt_text']:
                if field in i_data:
                    setattr(image, field, i_data[field])
            if 'is_primary' in i_data:
                image.is_primary = bool(i_data['is_primary'])
            if 'display_order' in i_data:
                try:
                    image.display_order = int(i_data['display_order'])
                except (ValueError, TypeError):
                    image.display_order = 0
            image.save()


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ['name', 'product', 'sku', 'size', 'color', 'price_override', 'stock_quantity', 'is_active', 'created_at']
    list_filter = ['product__store', 'product__category', 'is_active', 'created_at']
    search_fields = ['name', 'sku', 'size', 'color', 'product__name']
    raw_id_fields = ['product']
    fieldsets = [
        (None, {'fields': ['product', 'name', 'sku']}),
        ('Attributes', {'fields': ['size', 'color', 'material']}),
        ('Pricing & Stock', {'fields': ['price_override', 'stock_quantity', 'is_active']}),
        ('Timestamps', {'fields': ['created_at', 'updated_at'], 'classes': ['collapse']}),
    ]
    readonly_fields = ['created_at', 'updated_at']


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ['product', 'image_preview', 'is_primary', 'display_order', 'created_at']
    list_filter = ['product__store', 'is_primary', 'created_at']
    search_fields = ['product__name', 'alt_text']
    autocomplete_fields = ['product']
    fieldsets = [
        (None, {'fields': ['product', 'image_file', 'image', 'alt_text', 'is_primary', 'display_order']}),
        ('Timestamps', {'fields': ['created_at', 'updated_at'], 'classes': ['collapse']}),
    ]
    readonly_fields = ['created_at', 'updated_at', 'image', 'image_preview']

    def image_preview(self, obj):
        url = ''
        if obj.pk:
            url = obj.image or (obj.image_file.url if obj.image_file else '')
        if url:
            return format_html(
                '<img src="{}" style="max-height: 80px; max-width: 120px; border-radius: 4px; border: 1px solid #d1d5db;" alt="{}" />',
                url,
                obj.alt_text or ''
            )
        return '(No image)'
    image_preview.short_description = 'Preview'


@admin.register(ProductRequest)
class ProductRequestAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'category', 'status', 'created_at', 'updated_at']
    list_filter = ['status', 'category', 'created_at']
    search_fields = ['title', 'description', 'user__email', 'user__username']
    raw_id_fields = ['user', 'category']
    fieldsets = [
        (None, {'fields': ['user', 'title', 'description', 'category']}),
        ('Review', {'fields': ['status', 'admin_notes']}),
        ('Timestamps', {'fields': ['created_at', 'updated_at'], 'classes': ['collapse']}),
    ]
    readonly_fields = ['created_at', 'updated_at']


@admin.register(PromoBanner)
class PromoBannerAdmin(admin.ModelAdmin):
    list_display = ['title', 'order', 'is_active']
    list_editable = ['order', 'is_active']
    search_fields = ['title', 'subtitle']
    fieldsets = [
        (None, {'fields': ['title', 'title_accent', 'subtitle', 'cta_text', 'cta_link', 'image', 'bg_color', 'is_active', 'order']}),
    ]
