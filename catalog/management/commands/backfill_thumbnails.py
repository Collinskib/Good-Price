from django.core.management.base import BaseCommand

from catalog.models import ProductImage
from good_price.image_utils import make_thumbnail


class Command(BaseCommand):
    help = 'Generate thumbnails for product images that were uploaded before thumbnails existed.'

    def handle(self, *args, **options):
        images = ProductImage.objects.exclude(image_file='').filter(thumbnail='')
        count = 0
        for image in images:
            thumb = make_thumbnail(image.image_file)
            if thumb:
                image.thumbnail.save(thumb.name, thumb, save=False)
                image.save(update_fields=['thumbnail'])
                count += 1
        self.stdout.write(self.style.SUCCESS(f'Generated {count} thumbnails.'))
