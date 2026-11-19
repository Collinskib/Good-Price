import pytest
from django.urls import reverse

pytest.importorskip("playwright", reason="e2e tests require playwright + browser binaries")

from playwright.sync_api import sync_playwright


@pytest.mark.django_db
def test_login_create_account_chip(live_server):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        try:
            page.goto(live_server.url + reverse('accounts:login'))
            chip = page.get_by_role('link', name='Create a new account')
            chip.wait_for(state='visible')
            assert chip.is_visible()
            cls = chip.get_attribute('class') or ''
            assert 'rounded-full' in cls
            assert 'bg-primary' in cls
        finally:
            browser.close()
