import io
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from PIL import Image

from catalog.models import Product, ProductImage
from stores.models import Store


@pytest.mark.django_db
def test_admin_remove_bg_button(client):
    User = get_user_model()
    admin = User.objects.create_superuser(phone_number='+254700000001', password='testpass1')
    store = Store.objects.create(owner=admin, name='S', slug='s', status='active')
    product = Product.objects.create(store=store, name='Test Prod', slug='tp', base_price=10, stock_quantity=50)

    img = Image.new('RGB', (100, 100), 'red')
    b = io.BytesIO(); img.save(b, 'JPEG')
    pi = ProductImage.objects.create(product=product, alt_text='x', is_primary=True)
    pi.image_file.save('t.jpg', ContentFile(b.getvalue()), save=True)

    client.force_login(admin)

    # button renders on the changelist
    resp = client.get('/admin/catalog/product/')
    assert resp.status_code == 200 and b'Remove BG' in resp.content

    # view swaps the image for the processed PNG and regenerates the thumbnail
    fake_png = ContentFile(b.getvalue(), name='t_nobg.png')
    with patch('good_price.image_utils.remove_background', return_value=fake_png):
        resp = client.get(f'/admin/catalog/product/{product.pk}/remove-bg/')
    assert resp.status_code == 302
    pi.refresh_from_db()
    assert pi.image_file.name.endswith('.png')

    # unauthenticated users are bounced
    client.logout()
    resp = client.get(f'/admin/catalog/product/{product.pk}/remove-bg/')
    assert resp.status_code == 302 and 'login' in resp['Location']
