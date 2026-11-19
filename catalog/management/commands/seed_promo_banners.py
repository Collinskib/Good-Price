from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.conf import settings
from pathlib import Path
import urllib.request

from catalog.models import PromoBanner


class Command(BaseCommand):
    help = 'Seed sample promo banners for the homepage carousel'

    SAMPLE_BANNERS = [
        {
            'title': 'Durable',
            'title_accent': 'Cables',
            'subtitle': 'Charging & data cables for every device, at wholesale prices.',
            'cta_text': 'Shop Cables',
            'cta_link': '/catalog/browse/',
            'bg_color': '#FBE6D1',
            'image_url': 'https://cdn.pixabay.com/photo/2019/09/23/14/32/cable-4498741_1280.jpg',
            'order': 1,
        },
        {
            'title': 'Wireless',
            'title_accent': 'Earphones',
            'subtitle': 'Earbuds and in-ear headphones for music, calls, and workouts.',
            'cta_text': 'Shop Earphones',
            'cta_link': '/catalog/browse/',
            'bg_color': '#E8F4FD',
            'image_url': 'https://images.unsplash.com/photo-1560472355-af30e12ec1bd?w=1200&q=80',
            'order': 2,
        },
        {
            'title': 'Fast',
            'title_accent': 'Chargers',
            'subtitle': 'Wall chargers, car chargers, and power adapters for all your gadgets.',
            'cta_text': 'Shop Chargers',
            'cta_link': '/catalog/browse/',
            'bg_color': '#F2E8FF',
            'image_url': 'https://cdn.pixabay.com/photo/2018/04/15/03/18/travel-adapter-3320765_1280.jpg',
            'order': 3,
        },
    ]

    def handle(self, *args, **options):
        banners_dir = Path(settings.MEDIA_ROOT) / 'banners'
        banners_dir.mkdir(parents=True, exist_ok=True)

        # Remove previous seeded banners/images to keep re-runs clean
        PromoBanner.objects.filter(image__startswith='banners/seed_banner_').delete()
        for f in banners_dir.glob('seed_banner_*.jpg'):
            f.unlink(missing_ok=True)

        for i, data in enumerate(self.SAMPLE_BANNERS, start=1):
            self.stdout.write(f'Downloading image {i}...')
            try:
                req = urllib.request.Request(data['image_url'], headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=60) as response:
                    image_bytes = response.read()

                filename = f'seed_banner_{i}.jpg'
                banner = PromoBanner(
                    title=data['title'],
                    title_accent=data['title_accent'],
                    subtitle=data['subtitle'],
                    cta_text=data['cta_text'],
                    cta_link=data['cta_link'],
                    bg_color=data['bg_color'],
                    order=data['order'],
                    is_active=True,
                )
                banner.image.save(filename, ContentFile(image_bytes), save=True)
                self.stdout.write(self.style.SUCCESS(f'Created banner: {banner}'))
            except Exception as e:
                self.stderr.write(self.style.ERROR(f'Failed to download image {i}: {e}'))
