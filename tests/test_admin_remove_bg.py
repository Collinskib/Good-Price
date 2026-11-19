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
def test_admin_remove_bg_processes_remote_images(client):
    """CSV-imported products keep only a remote `image` URL — the action must
    download it, process it and store the result as an uploaded file."""
    User = get_user_model()
    admin = User.objects.create_superuser(phone_number='+254700000003', password='testpass1')
    store = Store.objects.create(owner=admin, name='S3', slug='s3', status='active')
    product = Product.objects.create(store=store, name='P3', slug='p3', base_price=10, stock_quantity=50)

    ProductImage.objects.create(
        product=product, image='https://cdn.example.com/jbl.jpg',
        alt_text='x', is_primary=True,
    )

    client.force_login(admin)

    remote = ContentFile(_jpeg_bytes(), name='jbl.jpg')
    fake_png = ContentFile(_jpeg_bytes(), name='nobg.png')
    with patch('good_price.image_utils.fetch_remote_image', return_value=remote) as mock_fetch, \
         patch('good_price.image_utils.remove_background', return_value=fake_png) as mock_rb:
        resp = client.get(f'/admin/catalog/product/{product.pk}/remove-bg/')
    assert resp.status_code == 302
    assert mock_fetch.call_count == 1
    assert mock_rb.call_count == 1
    pi = product.images.get()
    assert pi.image_file.name.endswith('.png')
    assert pi.image.startswith('/media/')


@pytest.mark.django_db
def test_admin_remove_bg_requires_login(client):
    resp = client.get('/admin/catalog/product/1/remove-bg/')
    assert resp.status_code == 302 and 'login' in resp['Location']
