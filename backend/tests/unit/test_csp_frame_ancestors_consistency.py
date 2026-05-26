"""
CSP frame-ancestors Consistency Unit Tests

Verifies that the backend CSP configuration is consistent with the frontend
and includes all required Shopify domains for iframe embedding.
Does not require database access.

Run with: pytest tests/unit/test_csp_frame_ancestors_consistency.py -v
"""

import pytest
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))


class TestBackendCspConfiguration:
    def test_main_py_contains_frame_ancestors_with_shopify_com(self):
        import app.main as main_module
        source = open(main_module.__file__, 'r', encoding='utf-8').read()
        assert 'frame-ancestors' in source
        assert 'https://*.shopify.com' in source
        assert 'https://*.myshopify.com' in source
        assert 'https://admin.shopify.com' in source

    def test_main_py_csp_includes_self(self):
        import app.main as main_module
        source = open(main_module.__file__, 'r', encoding='utf-8').read()
        assert "default-src 'self'" in source

    def test_main_py_csp_includes_cdn_shopify(self):
        import app.main as main_module
        source = open(main_module.__file__, 'r', encoding='utf-8').read()
        assert 'https://cdn.shopify.com' in source

    def test_main_py_csp_includes_connect_src_shopify(self):
        import app.main as main_module
        source = open(main_module.__file__, 'r', encoding='utf-8').read()
        assert 'connect-src' in source
        assert 'https://*.shopify.com' in source

    def test_main_py_frame_ancestors_order(self):
        import app.main as main_module
        source = open(main_module.__file__, 'r', encoding='utf-8').read()
        frame_ancestors_match = source.search(r'frame-ancestors[^;]+') if hasattr(source, 'search') else None
        frame_ancestors_block = source[source.find('frame-ancestors'):source.find('frame-ancestors') + 200]
        self_idx = frame_ancestors_block.find("'self'")
        shopify_idx = frame_ancestors_block.find('https://*.shopify.com')
        myshopify_idx = frame_ancestors_block.find('https://*.myshopify.com')
        admin_idx = frame_ancestors_block.find('https://admin.shopify.com')
        assert self_idx < admin_idx
        assert admin_idx < shopify_idx or shopify_idx < myshopify_idx


class TestBillingCallbackUrlConfiguration:
    def test_get_billing_callback_url_returns_base_url(self):
        from app.services.shopify_billing_service import get_billing_callback_url
        from app.core.config import settings
        callback_url = get_billing_callback_url()
        assert callback_url == settings.BASE_URL

    def test_get_app_url_returns_frontend_url(self):
        from app.services.shopify_billing_service import get_app_url
        from app.core.config import settings
        app_url = get_app_url()
        assert app_url == settings.FRONTEND_URL

    def test_billing_callback_url_is_valid_url(self):
        from urllib.parse import urlparse
        from app.services.shopify_billing_service import get_billing_callback_url
        callback_url = get_billing_callback_url()
        parsed = urlparse(callback_url)
        assert parsed.scheme in ('http', 'https')
        assert parsed.netloc

    def test_app_url_is_valid_url(self):
        from urllib.parse import urlparse
        from app.services.shopify_billing_service import get_app_url
        app_url = get_app_url()
        parsed = urlparse(app_url)
        assert parsed.scheme in ('http', 'https')
        assert parsed.netloc


class TestShopifyAppHandleConfiguration:
    def test_shopify_app_handle_is_set(self):
        from app.core.config import settings
        assert settings.SHOPIFY_APP_HANDLE
        assert isinstance(settings.SHOPIFY_APP_HANDLE, str)
        assert len(settings.SHOPIFY_APP_HANDLE) > 0

    def test_shopify_app_handle_matches_expected_format(self):
        from app.core.config import settings
        handle = settings.SHOPIFY_APP_HANDLE
        assert handle.replace('-', '').replace('_', '').isalnum()
        assert ' ' not in handle

    def test_shopify_app_handle_not_empty_or_default_placeholder(self):
        from app.core.config import settings
        assert settings.SHOPIFY_APP_HANDLE != ''
        assert settings.SHOPIFY_APP_HANDLE != 'your-app-handle'


class TestProductionConfigValidators:
    def test_base_url_not_localhost_in_production_mode(self):
        from app.core.config import settings
        if settings.ENVIRONMENT == 'production':
            assert 'localhost' not in settings.BASE_URL
            assert '127.0.0.1' not in settings.BASE_URL

    def test_base_url_not_dev_in_production_mode(self):
        from app.core.config import settings
        if settings.ENVIRONMENT == 'production':
            assert '-dev.' not in settings.BASE_URL
            assert 'revenue-dev' not in settings.BASE_URL

    def test_frontend_url_not_localhost_in_production_mode(self):
        from app.core.config import settings
        if settings.ENVIRONMENT == 'production':
            assert 'localhost' not in settings.FRONTEND_URL
            assert '127.0.0.1' not in settings.FRONTEND_URL
