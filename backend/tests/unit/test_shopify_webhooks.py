"""
Unit tests for Shopify Webhook Handlers

Tests the webhook handling functionality including:
- HMAC signature verification
- Subscription update handling
- Shop update handling
- Error handling
"""
import pytest
import json
import hmac
import hashlib
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import patch, MagicMock

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from app.api.v1.endpoints.shopify_webhooks import (
    verify_shopify_webhook,
    handle_subscription_update,
    handle_shop_update
)


class TestShopifyWebhookVerification:
    """Test cases for webhook HMAC verification"""
    
    def test_verify_shopify_webhook_valid_signature(self):
        """Test WH-001: Valid HMAC signature returns True"""
        # Arrange
        payload = b'{"test": "data"}'
        secret = 'test_secret'
        expected_hmac = hmac.new(
            secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        
        # Act
        result = verify_shopify_webhook(payload, expected_hmac, secret)
        
        # Assert
        assert result is True
    
    def test_verify_shopify_webhook_invalid_signature(self):
        """Test WH-002: Invalid HMAC signature returns False"""
        # Arrange
        payload = b'{"test": "data"}'
        secret = 'test_secret'
        invalid_hmac = 'invalid_hmac_signature'
        
        # Act
        result = verify_shopify_webhook(payload, invalid_hmac, secret)
        
        # Assert
        assert result is False
    
    def test_verify_shopify_webhook_missing_secret(self):
        """Test WH-003: No secret configured returns False"""
        # Arrange
        payload = b'{"test": "data"}'
        hmac_header = 'some_signature'
        
        # Act
        result = verify_shopify_webhook(payload, hmac_header, None)
        
        # Assert
        assert result is False
    
    def test_verify_shopify_webhook_missing_header(self):
        """Test WH-003: No HMAC header returns False"""
        # Arrange
        payload = b'{"test": "data"}'
        secret = 'test_secret'
        
        # Act
        result = verify_shopify_webhook(payload, None, secret)
        
        # Assert
        assert result is False


class TestSubscriptionUpdateHandler:
    """Test cases for subscription update webhook handling"""
    
    @pytest.mark.asyncio
    async def test_handle_subscription_update_active(self, monkeypatch):
        """Test WH-004: Subscription activated updates DB to active status"""
        # Arrange
        store_id = uuid4()
        subscription_id = uuid4()
        shopify_sub_id = "1234567890"
        
        payload = {
            "app_subscription": {
                "id": f"gid://shopify/AppSubscription/{shopify_sub_id}",
                "name": "Growth",
                "status": "ACTIVE",
                "test": False,
                "createdAt": datetime.now(timezone.utc).isoformat(),
                "currentPeriodEnd": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            },
            "shop_domain": "test-store.myshopify.com"
        }
        
        # Mock store
        mock_store = MagicMock()
        mock_store.id = store_id
        mock_store.domain = "test-store.myshopify.com"
        
        # Mock subscription
        mock_subscription = MagicMock()
        mock_subscription.id = subscription_id
        mock_subscription.shopify_subscription_id = shopify_sub_id
        mock_subscription.status = "pending"
        mock_subscription.scheduled_plan_id = None
        
        with patch('app.api.v1.endpoints.shopify_webhooks.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Setup query results
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_store,      # First call - find store
                mock_subscription  # Second call - find subscription
            ]
            
            # Act
            result = await handle_subscription_update(payload, "test-store.myshopify.com")
            
            # Assert
            assert result['success'] is True
            assert result['status'] == 'active'
            assert mock_subscription.status == 'active'
            mock_session.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_handle_subscription_update_cancelled(self, monkeypatch):
        """Test WH-005: Subscription cancelled updates DB to cancelled status"""
        # Arrange
        store_id = uuid4()
        subscription_id = uuid4()
        shopify_sub_id = "1234567890"
        
        payload = {
            "app_subscription": {
                "id": f"gid://shopify/AppSubscription/{shopify_sub_id}",
                "name": "Growth",
                "status": "CANCELLED",
                "test": False,
                "createdAt": datetime.now(timezone.utc).isoformat(),
                "currentPeriodEnd": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            },
            "shop_domain": "test-store.myshopify.com"
        }
        
        # Mock store and subscription
        mock_store = MagicMock()
        mock_store.id = store_id
        
        mock_subscription = MagicMock()
        mock_subscription.id = subscription_id
        mock_subscription.shopify_subscription_id = shopify_sub_id
        mock_subscription.status = "active"
        mock_subscription.cancelled_at = None
        
        with patch('app.api.v1.endpoints.shopify_webhooks.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_store,
                mock_subscription
            ]
            
            # Act
            result = await handle_subscription_update(payload, "test-store.myshopify.com")
            
            # Assert
            assert result['success'] is True
            assert result['status'] == 'cancelled'
            assert mock_subscription.status == 'cancelled'
            assert mock_subscription.cancelled_at is not None
            mock_session.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_handle_subscription_update_applies_scheduled_change(self, monkeypatch):
        """Test WH-006: Webhook applies pending change - plan ID updated, scheduled fields cleared"""
        # Arrange
        store_id = uuid4()
        subscription_id = uuid4()
        current_plan_id = uuid4()
        scheduled_plan_id = uuid4()
        shopify_sub_id = "1234567890"
        
        payload = {
            "app_subscription": {
                "id": f"gid://shopify/AppSubscription/{shopify_sub_id}",
                "name": "Starter",
                "status": "ACTIVE",
                "test": False,
                "createdAt": datetime.now(timezone.utc).isoformat(),
                "currentPeriodEnd": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            },
            "shop_domain": "test-store.myshopify.com"
        }
        
        # Mock store and subscription with scheduled change
        mock_store = MagicMock()
        mock_store.id = store_id
        
        mock_subscription = MagicMock()
        mock_subscription.id = subscription_id
        mock_subscription.plan_id = current_plan_id
        mock_subscription.shopify_subscription_id = shopify_sub_id
        mock_subscription.scheduled_plan_id = scheduled_plan_id
        mock_subscription.scheduled_change_date = datetime.now(timezone.utc) + timedelta(days=15)
        
        with patch('app.api.v1.endpoints.shopify_webhooks.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            mock_session