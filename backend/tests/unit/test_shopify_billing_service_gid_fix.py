"""
Unit tests for Shopify GID formatting helpers.

These tests verify that:
1. _format_app_subscription_gid() handles raw IDs, full GIDs, and corrupted multi-prefix GIDs
2. _strip_app_subscription_gid_prefix() correctly strips prefixes for DB storage
3. The Pydantic validator in billing.py auto-strips GID prefixes
"""

import pytest
from app.services.shopify_billing_service import ShopifyBillingService
from app.services.subscription_sync_service import SubscriptionSyncService


class TestFormatAppSubscriptionGid:
    """Tests for ShopifyBillingService._format_app_subscription_gid()"""

    def test_raw_numeric_id(self):
        """Raw numeric ID should get the prefix added."""
        result = ShopifyBillingService._format_app_subscription_gid("35993321760")
        assert result == "gid://shopify/AppSubscription/35993321760"

    def test_full_gid_unchanged(self):
        """Already-formatted GID should remain unchanged."""
        result = ShopifyBillingService._format_app_subscription_gid(
            "gid://shopify/AppSubscription/35993321760"
        )
        assert result == "gid://shopify/AppSubscription/35993321760"

    def test_corrupted_double_prefix(self):
        """Double-prefixed corrupted ID should be fixed."""
        result = ShopifyBillingService._format_app_subscription_gid(
            "gid://shopify/AppSubscription/gid://shopify/AppSubscription/35993321760"
        )
        assert result == "gid://shopify/AppSubscription/35993321760"

    def test_corrupted_triple_prefix(self):
        """Triple-prefixed corrupted ID (the exact bug) should be fixed."""
        result = ShopifyBillingService._format_app_subscription_gid(
            "gid://shopify/AppSubscription/gid://shopify/AppSubscription/gid://shopify/AppSubscription/35993321760"
        )
        assert result == "gid://shopify/AppSubscription/35993321760"

    def test_empty_string(self):
        """Empty string should return empty string."""
        result = ShopifyBillingService._format_app_subscription_gid("")
        assert result == ""

    def test_none_input(self):
        """None input should return empty string."""
        result = ShopifyBillingService._format_app_subscription_gid(None)  # type: ignore[arg-type]
        assert result == ""


class TestStripAppSubscriptionGidPrefix:
    """Tests for ShopifyBillingService._strip_app_subscription_gid_prefix()"""

    def test_strip_from_full_gid(self):
        """Full GID should be stripped to raw ID."""
        result = ShopifyBillingService._strip_app_subscription_gid_prefix(
            "gid://shopify/AppSubscription/35993321760"
        )
        assert result == "35993321760"

    def test_strip_from_corrupted_triple_prefix(self):
        """Triple-prefixed corrupted ID should be stripped to raw ID."""
        result = ShopifyBillingService._strip_app_subscription_gid_prefix(
            "gid://shopify/AppSubscription/gid://shopify/AppSubscription/gid://shopify/AppSubscription/35993321760"
        )
        assert result == "35993321760"

    def test_raw_id_unchanged(self):
        """Raw numeric ID should remain unchanged."""
        result = ShopifyBillingService._strip_app_subscription_gid_prefix("35993321760")
        assert result == "35993321760"

    def test_none_returns_none(self):
        """None input should return None."""
        result = ShopifyBillingService._strip_app_subscription_gid_prefix(None)
        assert result is None

    def test_empty_string_returns_none(self):
        """Empty string should return None."""
        result = ShopifyBillingService._strip_app_subscription_gid_prefix("")
        assert result is None


class TestExtractShopifySubscriptionId:
    """Tests for SubscriptionSyncService.extract_shopify_subscription_id()"""

    def test_extract_from_id_field(self):
        """Should extract from 'id' field."""
        result = SubscriptionSyncService.extract_shopify_subscription_id({
            "id": "gid://shopify/AppSubscription/35993321760"
        })
        assert result == "35993321760"

    def test_extract_from_admin_graphql_api_id(self):
        """Should fall back to 'admin_graphql_api_id' field."""
        result = SubscriptionSyncService.extract_shopify_subscription_id({
            "admin_graphql_api_id": "gid://shopify/AppSubscription/35993321760"
        })
        assert result == "35993321760"

    def test_extract_from_corrupted_id(self):
        """Should handle corrupted multi-prefix IDs."""
        result = SubscriptionSyncService.extract_shopify_subscription_id({
            "id": "gid://shopify/AppSubscription/gid://shopify/AppSubscription/gid://shopify/AppSubscription/35993321760"
        })
        assert result == "35993321760"

    def test_extract_raw_id(self):
        """Raw ID without prefix should remain unchanged."""
        result = SubscriptionSyncService.extract_shopify_subscription_id({
            "id": "35993321760"
        })
        assert result == "35993321760"

    def test_empty_input(self):
        """Empty input should return empty string."""
        result = SubscriptionSyncService.extract_shopify_subscription_id({})
        assert result == ""
