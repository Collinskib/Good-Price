from django.core.management.base import BaseCommand

from catalog.models import Category, ProductImage
from good_price.image_utils import make_thumbnail


class Command(BaseCommand):
    help = 'Generate thumbnails for product and category images that were uploaded before thumbnails existed.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Regenerate all thumbnails using the current image format/settings.',
        )

    def handle(self, *args, **options):
        force = options['force']

        images = ProductImage.objects.exclude(image_file='')
        if not force:
            images = images.filter(thumbnail='')
        count = 0
        for image in images:
            if self._regenerate(image, force):
                count += 1
        self.stdout.write(self.style.SUCCESS(f'Generated {count} product thumbnails.'))

        categories = Category.objects.exclude(image_file='').exclude(image_file=None)
        if not force:
            categories = categories.filter(thumbnail='')
        count = 0
        for category in categories:
            if self._regenerate(category, force):
                count += 1
        self.stdout.write(self.style.SUCCESS(f'Generated {count} category thumbnails.'))

    def _regenerate(self, instance, force):
        old_thumbnail = instance.thumbnail.name if force and instance.thumbnail else ''
        thumb = make_thumbnail(instance.image_file)
        if not thumb:
            return False

        instance.thumbnail.save(thumb.name, thumb, save=False)
        instance.save(update_fields=['thumbnail'])

        if old_thumbnail and old_thumbnail != instance.thumbnail.name:
            instance.thumbnail.storage.delete(old_thumbnail)
        return True
