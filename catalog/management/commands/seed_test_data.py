from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from catalog.models import Category, Product, ProductImage, ProductVariant
from stores.models import Store

User = get_user_model()


class Command(BaseCommand):
    help = 'Seed fake categories, stores, and products for local testing. Safe to re-run.'

    def handle(self, *args, **options):
        owner = self._make_user('+254700000001', 'demo-vendor@example.com', 'Demo', 'Vendor')
        owner2 = self._make_user('+254700000002', 'demo-vendor2@example.com', 'Wanjiku', 'Mwangi')

        store1 = self._make_store(owner, 'TechHub Nairobi', 'Electronics and gadgets at wholesale prices.')
        store2 = self._make_store(owner2, 'Jua Kali Home Goods', 'Quality home and kitchen essentials.')

        categories = self._make_categories()

        self._make_products(store1, store2, categories)

        self.stdout.write(self.style.SUCCESS(
            f'Done. Categories: {Category.objects.count()}, '
            f'Products: {Product.objects.count()}, '
            f'Stores: {Store.objects.count()}'
        ))
        self.stdout.write('Store owner logins: +254700000001 / +254700000002 (password: testpass123)')

    def _make_user(self, phone, email, first, last):
        user, created = User.objects.get_or_create(
            phone_number=phone,
            defaults={
                'email': email,
                'first_name': first,
                'last_name': last,
                'roles': [User.Role.STORE_OWNER],
                'terms_accepted': True,
            },
        )
        if created:
            user.set_password('testpass123')
            user.save()
            self.stdout.write(f'Created user {phone}')
        return user

    def _make_store(self, owner, name, description):
        store, created = Store.objects.get_or_create(
            name=name,
            defaults={
                'owner': owner,
                'description': description,
                'store_type': Store.StoreType.VENDOR,
                'status': Store.Status.APPROVED,
                'contact_email': owner.email,
                'contact_phone': owner.phone_number,
            },
        )
        if created:
            self.stdout.write(f'Created store {name}')
        return store

    def _make_categories(self):
        tree = {
            'Electronics': ['Phones & Accessories', 'Audio', 'Computers'],
            'Home & Kitchen': ['Cookware', 'Home Decor'],
            'Fashion': ['Men\'s Clothing', 'Women\'s Clothing'],
            'Beauty & Personal Care': [],
            'Sports & Outdoors': [],
            'Groceries': [],
        }
        categories = {}
        for parent_name, children in tree.items():
            parent, created = Category.objects.get_or_create(
                name=parent_name,
                defaults={'description': f'{parent_name} products'},
            )
            categories[parent_name] = parent
            if created:
                self.stdout.write(f'Created category {parent_name}')
            for child_name in children:
                child, created = Category.objects.get_or_create(
                    name=child_name,
                    defaults={'parent': parent, 'description': f'{child_name} products'},
                )
                categories[child_name] = child
                if created:
                    self.stdout.write(f'Created category {child_name}')
        return categories

    def _make_products(self, store1, store2, categories):
        # (name, store, category, retail, wholesale, stock, on_offer)
        products = [
            ('Samsung Galaxy A15 128GB', store1, 'Phones & Accessories', 18500, 17200, 25, True),
            ('Tecno Spark 20 256GB', store1, 'Phones & Accessories', 14999, 13800, 40, False),
            ('Anker Soundcore R50i Earbuds', store1, 'Audio', 3200, 2750, 60, True),
            ('JBL Tune 510BT Headphones', store1, 'Audio', 5500, 4900, 15, False),
            ('Oraimo 20000mAh Power Bank', store1, 'Phones & Accessories', 2800, 2400, 80, True),
            ('HP 15.6" Laptop Backpack', store1, 'Computers', 3500, 3000, 30, False),
            ('Wireless Mouse M220 Silent', store1, 'Computers', 1200, 950, 100, False),
            ('Non-Stick Sufuria Set 5pc', store2, 'Cookware', 4500, 3900, 20, True),
            ('Electric Kettle 1.8L', store2, 'Cookware', 2100, 1800, 35, False),
            ('Wall-Mounted Mirror 60cm', store2, 'Home Decor', 3800, 3300, 12, False),
            ('Men\'s Cotton T-Shirt', store2, 'Men\'s Clothing', 800, 600, 150, False),
            ('Women\'s Ankara Dress', store2, 'Women\'s Clothing', 2500, 2100, 25, True),
            ('Shea Butter Body Lotion 400ml', store2, 'Beauty & Personal Care', 950, 750, 70, False),
            ('Football Size 5', store2, 'Sports & Outdoors', 1500, 1200, 45, False),
            ('Basmati Rice 5kg', store2, 'Groceries', 1100, 980, 200, False),
            ('Fresh Kenyan Coffee 500g', store2, 'Groceries', 850, 720, 90, True),
        ]

        for i, (name, store, cat_name, retail, wholesale, stock, on_offer) in enumerate(products, start=1):
            product, created = Product.objects.get_or_create(
                store=store,
                name=name,
                defaults={
                    'category': categories[cat_name],
                    'description': (
                        f'{name} — genuine product sourced directly from authorized '
                        f'distributors. Bulk discounts available for wholesale buyers.'
                    ),
                    'key_features': ['Genuine product', '1-year warranty', 'Countrywide delivery'],
                    'base_price': Decimal(retail),
                    'retail_price': Decimal(retail),
                    'wholesale_price': Decimal(wholesale),
                    'initial_buying_price': Decimal(wholesale) * Decimal('0.8'),
                    'stock_quantity': stock,
                    'wholesale_minimum_quantity': 5,
                    'is_on_offer': on_offer,
                    'is_active': True,
                },
            )
            if not created:
                continue

            ProductImage.objects.create(
                product=product,
                image=f'https://picsum.photos/seed/gp-{product.slug}/600/600',
                alt_text=name,
                is_primary=True,
            )
            self.stdout.write(f'Created product {name}')

        self._make_variants(store1, store2, categories)

    def _make_variants(self, store1, store2, categories):
        # A product with size/color variants to exercise variant logic
        shirt, created = Product.objects.get_or_create(
            store=store2,
            name='Plain Polo Shirt',
            defaults={
                'category': categories["Men's Clothing"],
                'description': 'Classic cotton polo shirt, available in multiple sizes and colours.',
                'key_features': ['100% cotton', 'Multiple colours', 'Sizes S–XXL'],
                'base_price': Decimal('1200'),
                'retail_price': Decimal('1200'),
                'wholesale_price': Decimal('950'),
                'stock_quantity': 0,
                'wholesale_minimum_quantity': 10,
                'is_active': True,
            },
        )
        if not created:
            return

        ProductImage.objects.create(
            product=shirt,
            image=f'https://picsum.photos/seed/gp-{shirt.slug}/600/600',
            alt_text=shirt.name,
            is_primary=True,
        )

        n = 0
        for size in ['S', 'M', 'L', 'XL', 'XXL']:
            for color in ['Black', 'White', 'Navy']:
                n += 1
                ProductVariant.objects.get_or_create(
                    product=shirt,
                    sku=f'SEED-POLO-{size}-{color.upper()}',
                    defaults={
                        'name': f'{size}, {color}',
                        'size': size,
                        'color': color,
                        'stock_quantity': 20,
                    },
                )
        self.stdout.write(f'Created product {shirt.name} with {n} variants')

        # An unlimited-stock product to exercise always_in_stock
        voucher, created = Product.objects.get_or_create(
            store=store1,
            name='KES 1000 Gift Voucher',
            defaults={
                'category': categories['Electronics'],
                'description': 'Digital gift voucher redeemable on any product.',
                'key_features': ['Instant delivery', 'No expiry'],
                'base_price': Decimal('1000'),
                'retail_price': Decimal('1000'),
                'wholesale_price': Decimal('950'),
                'always_in_stock': True,
                'is_active': True,
            },
        )
        if created:
            ProductImage.objects.create(
                product=voucher,
                image=f'https://picsum.photos/seed/gp-{voucher.slug}/600/600',
                alt_text=voucher.name,
                is_primary=True,
            )
            self.stdout.write(f'Created product {voucher.name}')
