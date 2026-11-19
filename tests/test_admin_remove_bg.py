import io
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from PIL import Image

from catalog.models import Product, ProductImage
from stores.models import Store


def _jpeg_bytes(color='red'):
    img = Image.new('RGB', (100, 100), color)
    b = io.BytesIO()
    img.save(b, 'JPEG')
    return b.getvalue()


def _rgba_png_bytes():
    img = Image.new('RGBA', (100, 100), (255, 0, 0, 0))
    b = io.BytesIO()
    img.save(b, 'PNG')
    return b.getvalue()


@pytest.mark.django_db
def test_admin_remove_bg_button(client):
    User = get_user_model()
    admin = User.objects.create_superuser(phone_number='+254700000001', password='testpass1')
    store = Store.objects.create(owner=admin, name='S', slug='s', status='active')
    product = Product.objects.create(store=store, name='Test Prod', slug='tp', base_price=10, stock_quantity=50)

    pi1 = ProductImage.objects.create(product=product, alt_text='x', is_primary=True)
    pi1.image_file.save('a.jpg', ContentFile(_jpeg_bytes()), save=True)
    pi2 = ProductImage.objects.create(product=product, alt_text='y')
    pi2.image_file.save('b.jpg', ContentFile(_jpeg_bytes('blue')), save=True)

    client.force_login(admin)

    # button renders on the changelist
    resp = client.get('/admin/catalog/product/')
    assert resp.status_code == 200 and b'Remove BG' in resp.content

    # the view processes EVERY uploaded image of the product
    fake_png = ContentFile(_jpeg_bytes(), name='nobg.png')
    with patch('good_price.image_utils.remove_background', return_value=fake_png) as mock_rb:
        resp = client.get(f'/admin/catalog/product/{product.pk}/remove-bg/')
    assert resp.status_code == 302
    assert mock_rb.call_count == 2
    pi1.refresh_from_db()
    pi2.refresh_from_db()
    assert pi1.image_file.name.endswith('.png')
    assert pi2.image_file.name.endswith('.png')


@pytest.mark.django_db
def test_admin_remove_bg_skips_transparent(client):
    User = get_user_model()
    admin = User.objects.create_superuser(phone_number='+254700000002', password='testpass1')
    store = Store.objects.create(owner=admin, name='S2', slug='s2', status='active')
    product = Product.objects.create(store=store, name='P2', slug='p2', base_price=10, stock_quantity=50)

    pi1 = ProductImage.objects.create(product=product, alt_text='x', is_primary=True)
    pi1.image_file.save('a.jpg', ContentFile(_jpeg_bytes()), save=True)
    pi2 = ProductImage.objects.create(product=product, alt_text='y')
    pi2.image_file.save('b.png', ContentFile(_rgba_png_bytes()), save=True)

    client.force_login(admin)

    fake_png = ContentFile(_jpeg_bytes(), name='nobg.png')
    with patch('good_price.image_utils.remove_background', return_value=fake_png) as mock_rb:
        resp = client.get(f'/admin/catalog/product/{product.pk}/remove-bg/')
    assert resp.status_code == 302
    # only the opaque JPEG was processed; the transparent PNG was skipped
    assert mock_rb.call_count == 1


@pytest.mark.django_db
def test_admin_remove_bg_requires_login(client):
    resp = client.get('/admin/catalog/product/1/remove-bg/')
    assert resp.status_code == 302 and 'login' in resp['Location']
