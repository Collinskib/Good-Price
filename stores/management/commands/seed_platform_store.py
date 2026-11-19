from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from stores.models import Store

User = get_user_model()


class Command(BaseCommand):
    help = 'Seeds the platform store for the site owner'
    
    def handle(self, *args, **options):
        # Check if platform store already exists
        if Store.objects.filter(store_type=Store.StoreType.PLATFORM).exists():
            self.stdout.write(self.style.SUCCESS('Platform store already exists'))
            return
        
        # Get or create the platform admin user
        platform_email = 'admin@goodprice.com'
        platform_user, created = User.objects.get_or_create(
            email=platform_email,
            defaults={
                'username': 'platform_admin',
                'first_name': 'Platform',
                'last_name': 'Admin',
                'roles': [User.Role.PLATFORM_ADMIN, User.Role.STORE_OWNER],
                'is_staff': True,
                'is_superuser': True,
            }
        )
        
        if created:
            platform_user.set_password('admin123')
            platform_user.save()
            self.stdout.write(self.style.SUCCESS(f'Created platform admin user: {platform_email}'))
        
        # Create the platform store
        platform_store = Store.objects.create(
            owner=platform_user,
            name='Geopa Platform',
            slug='good-price-platform',
            description='The official Geopa Phone accessories Kenya platform store. All platform-owned products are sold through this store.',
            store_type=Store.StoreType.PLATFORM,
            status=Store.Status.APPROVED,
            commission_rate=0,
            contact_email=platform_email,
            contact_phone='+1-555-PLATFORM',
        )
        
        self.stdout.write(self.style.SUCCESS(f'Created platform store: {platform_store.name} (slug: {platform_store.slug})'))
        
        # Ensure user has platform_admin and store_owner roles
        platform_user.add_role(User.Role.PLATFORM_ADMIN)
        platform_user.add_role(User.Role.STORE_OWNER)
        platform_user.save()
        
        self.stdout.write(self.style.SUCCESS('Platform store seeded successfully!'))
