import io

import pytest
from PIL import Image

from catalog.models import Category, Product, ProductImage
from stores.models import Store
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

User = get_user_model()


def _png(width=1600, height=1200):
    buf = io.BytesIO()
    Image.new('RGB', (width, height), (16, 185, 129)).save(buf, format='PNG')
    return SimpleUploadedFile('photo.png', buf.getvalue(), content_type='image/png')


@pytest.mark.django_db
class TestProductImageThumbnails:
    def _product(self):
        owner = User.objects.create_user(email='o@t.com', username='owner1')
        store = Store.objects.create(
            owner=owner, name='S', slug='s1', status=Store.Status.APPROVED,
            store_type=Store.StoreType.VENDOR,
        )
        category = Category.objects.create(name='C', slug='c1')
        return Product.objects.create(
            store=store, category=category, name='P', slug='p1',
            base_price='10.00', stock_quantity=5,
        )

    def test_thumbnail_generated_on_upload(self):
        image = ProductImage.objects.create(
            product=self._product(), image_file=_png(), is_primary=True,
        )
        assert image.thumbnail
        assert '_thumb' in image.thumbnail.name
        assert image.thumbnail.name.endswith('.webp')
        with Image.open(image.thumbnail) as thumb:
            assert thumb.format == 'WEBP'
            assert max(thumb.size) <= 800
        assert image.image == image.image_file.url

    def test_thumbnail_regenerated_via_backfill(self):
        from django.core.management import call_command
        image = ProductImage.objects.create(
            product=self._product(), image_file=_png(), is_primary=True,
        )
        # Simulate a pre-thumbnails row
        ProductImage.objects.filter(pk=image.pk).update(thumbnail='')
        call_command('backfill_thumbnails')
        image.refresh_from_db()
        assert image.thumbnail

    def test_display_url_falls_back_to_uploaded_file(self):
        image = ProductImage.objects.create(
            product=self._product(), image_file=_png(), is_primary=True,
        )
        ProductImage.objects.filter(pk=image.pk).update(image='', thumbnail='')
        image.refresh_from_db()
        assert image.display_url == image.image_file.url
