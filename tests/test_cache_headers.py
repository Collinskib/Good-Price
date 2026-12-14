import gzip

import pytest


@pytest.mark.django_db
def test_public_page_cache_control(client):
    response = client.get('/')
    assert response.status_code == 200
    cc = response.get('Cache-Control', '')
    assert 'max-age=300' in cc
    assert 'private' in cc
    vary = response.get('Vary', '')
    assert 'Cookie' in vary


@pytest.mark.django_db
def test_authenticated_page_not_cached(client, django_user_model):
    user = django_user_model.objects.create_user(
        username='cachetest', password='testpass123', email='cache@example.com'
    )
    client.force_login(user)
    response = client.get('/auth/login/')
    assert response.status_code == 200
    cc = response.get('Cache-Control', '')
    assert 'no-cache' in cc


@pytest.mark.django_db
def test_service_worker_no_cache(client):
    response = client.get('/static/js/service-worker.js')
    # WhiteNoise serves the file; middleware overrides Cache-Control.
    assert response.status_code == 200
    cc = response.get('Cache-Control', '')
    assert 'no-cache' in cc
    assert 'no-store' in cc


@pytest.mark.django_db
def test_public_html_is_gzipped_when_client_accepts_it(client):
    response = client.get('/', HTTP_ACCEPT_ENCODING='gzip')
    assert response.status_code == 200
    assert response.get('Content-Encoding') == 'gzip'
    assert b'Geopa' in gzip.decompress(response.content)
