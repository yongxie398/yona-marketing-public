"""
Unit tests for BillingService plan change functionality

Tests the plan upgrade/downgrade logic including:
- Upgrade from Starter to Growth (immediate)
- Downgrade from Growth to Starter (immediate)
- Same plan changes
- Error handling
"""
import pytest
from uuid import uuid4, UUID
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock, AsyncMock
import asyncio

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from app.services.billing_service import BillingService


class TestBillingServicePlanChanges:
    """Test cases for BillingService plan change functionality"""
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_upgrade_starter_to_growth(self, monkeypatch):
        """Test PU-001: Upgrade from $0 to $29 plan returns immediate action"""
        # Arrange
        store_id = uuid4()
        growth_plan_id = uuid4()
        
        # Mock store
        mock_store = MagicMock()
        mock_store.domain = "test-store.myshopify.com"
        mock_store.access_token = "test_token"
        
        # Mock subscription
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.plan_id = uuid4()
        mock_subscription.shopify_subscription_id = "sub_123"
        
        # Mock plans
        mock_current_plan = MagicMock()
        mock_current_plan.price_monthly = 0
        
        mock_growth_plan = MagicMock()
        mock_growth_plan.price_monthly = 29
        mock_growth_plan.name = "Growth"
        mock_growth_plan.slug = "growth"
        mock_growth_plan.revenue_share_percentage = 1.5
        
        # Mock Shopify response
        mock_shopify_result = {
            "subscription_id": "new_sub_123",
            "confirmation_url": "https://test-store.myshopify.com/admin/apps/yona-marketing/billing/confirm",
            "status": "PENDING"
        }
        
        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Setup query results
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,  # First call - subscription
                mock_current_plan,  # Second call - current plan
                mock_growth_plan,   # Third call - new plan
                mock_store          # Fourth call - store
            ]
            
            with patch('app.services.billing_service.ShopifyBillingService.update_app_subscription_plan', new_callable=AsyncMock) as mock_shopify:
                mock_shopify.return_value = mock_shopify_result
                
                # Act
                result = await BillingService.update_subscription_plan(
                    store_id=store_id,
                    new_plan_id=growth_plan_id,
                    return_url="https://test-store.myshopify.com/admin/apps/yona-marketing/billing"
                )
                
                # Assert
                assert result['action'] == 'immediate'
                assert result['is_upgrade'] is True
                assert result['confirmation_url'] is not None
                assert 'Growth' in result['message']
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_downgrade_growth_to_starter(self, monkeypatch):
        """Test PU-002: Downgrade from $29 to $0 plan returns immediate action"""
        # Arrange
        store_id = uuid4()
        starter_plan_id = uuid4()
        growth_plan_id = uuid4()
        
        period_end = datetime.now(timezone.utc) + timedelta(days=15)
        
        # Mock subscription
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.plan_id = growth_plan_id
        mock_subscription.current_period_end = period_end
        mock_subscription.scheduled_plan_id = None
        mock_subscription.scheduled_change_date = None
        
        # Mock plans
        mock_growth_plan = MagicMock()
        mock_growth_plan.price_monthly = 29
        
        mock_starter_plan = MagicMock()
        mock_starter_plan.price_monthly = 0
        mock_starter_plan.name = "Starter"
        mock_starter_plan.slug = "starter"
        mock_starter_plan.revenue_share_percentage = 2.5
        
        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Setup query results
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,  # subscription
                mock_growth_plan,   # current plan
                mock_starter_plan,  # new plan
                MagicMock()         # store
            ]
            
            # Act
            result = await BillingService.update_subscription_plan(
                store_id=store_id,
                new_plan_id=starter_plan_id
            )
            
            # Assert
            assert result['action'] == 'immediate'
            assert result['is_downgrade'] is True
            assert 'scheduled_date' not in result
            assert 'Starter' in result['message']
            
            assert mock_subscription.scheduled_plan_id is None
            assert mock_subscription.scheduled_change_date is None
            mock_session.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_same_plan(self, monkeypatch):
        """Test PU-003: Attempt to change to same plan returns none action"""
        # Arrange
        store_id = uuid4()
        plan_id = uuid4()
        
        # Mock subscription
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.plan_id = plan_id
        
        # Mock plan
        mock_plan = MagicMock()
        mock_plan.price_monthly = 0
        
        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Setup query results
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,  # subscription
                mock_plan,          # current plan (same as new)
                mock_plan,          # new plan (same as current)
                MagicMock()         # store
            ]
            
            # Act - Try to "upgrade" to same plan
            result = await BillingService.update_subscription_plan(
                store_id=store_id,
                new_plan_id=plan_id
            )
            
            # Assert
            assert result['action'] == 'none'
            assert 'Already on this plan' in result['message']
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_no_subscription(self, monkeypatch):
        """Test PU-004: No active subscription returns error"""
        # Arrange
        store_id = uuid4()
        growth_plan_id = uuid4()
        
        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # No subscription found
            mock_session.query.return_value.filter.return_value.first.return_value = None
            
            # Act
            result = await BillingService.update_subscription_plan(
                store_id=store_id,
                new_plan_id=growth_plan_id
            )
            
            # Assert
            assert result['action'] == 'error'
            assert 'No active subscription found' in result['message']
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_store_not_found(self, monkeypatch):
        """Test PU-005: Store doesn't exist returns error"""
        # Arrange
        store_id = uuid4()
        growth_plan_id = uuid4()
        
        # Mock subscription
        mock_subscription = MagicMock()
        
        # Mock plans with actual price values
        mock_current_plan = MagicMock()
        mock_current_plan.price_monthly = 0
        
        mock_new_plan = MagicMock()
        mock_new_plan.price_monthly = 29
        
        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Setup query results - subscription exists but store doesn't
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,  # subscription found
                mock_current_plan,  # current plan
                mock_new_plan,      # new plan
                None                # store not found
            ]
            
            # Act
            result = await BillingService.update_subscription_plan(
                store_id=store_id,
                new_plan_id=growth_plan_id
            )
            
            # Assert
            assert result['action'] == 'error'
            assert 'Store not found' in result['message']
    
    @pytest.mark.asyncio
    async def test_cancel_scheduled_plan_change_success(self, monkeypatch):
        """Test PU-006: Cancel pending downgrade success - marks pending, doesn't clear fields immediately"""
        # Arrange
        store_id = uuid4()
        starter_plan_id = uuid4()

        # Mock subscription with scheduled change
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.scheduled_plan_id = starter_plan_id
        mock_subscription.scheduled_change_date = datetime.now(timezone.utc) + timedelta(days=15)
        mock_subscription.pending_cancellation = False
        mock_subscription.pending_cancellation_created_at = None

        # Mock store
        mock_store = MagicMock()
        mock_store.domain = "test-store.myshopify.com"
        mock_store.myshopify_domain = "test-store.myshopify.com"
        mock_store.access_token = "test_token"

        # Mock current plan
        mock_current_plan = MagicMock()
        mock_current_plan.name = "Growth"
        mock_current_plan.slug = "growth"
        mock_current_plan.price_monthly = 29
        mock_current_plan.revenue_share_percentage = 1.5

        # Mock Shopify response
        mock_shopify_result = {
            "subscription_id": "new_sub_123",
            "confirmation_url": "https://test-store.myshopify.com/admin/apps/yona-marketing/billing/confirm",
            "status": "PENDING"
        }

        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)

            # Setup query results for subscription, current_plan, store
            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,  # subscription
                mock_current_plan,  # current plan
                mock_store          # store
            ]

            with patch('app.services.billing_service.ShopifyBillingService.update_app_subscription_plan', new_callable=AsyncMock) as mock_shopify:
                mock_shopify.return_value = mock_shopify_result

                # Act
                result = await BillingService.cancel_scheduled_plan_change(store_id)

                # Assert
                assert result['success'] is True
                assert 'cancellation requested' in result['message'].lower() or 'approve' in result['message'].lower()

                # Verify scheduled fields are NOT cleared immediately (they clear after Shopify approval)
                # Instead, pending_cancellation flag is set
                assert mock_subscription.pending_cancellation is True
                assert mock_subscription.pending_cancellation_created_at is not None
                # scheduled_plan_id and scheduled_change_date should still be set
                assert mock_subscription.scheduled_plan_id == starter_plan_id
                assert mock_subscription.scheduled_change_date is not None
                mock_session.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_cancel_scheduled_plan_change_none_pending(self, monkeypatch):
        """Test PU-007: Cancel when no pending change returns error"""
        # Arrange
        store_id = uuid4()
        
        # Mock subscription without scheduled change
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.scheduled_plan_id = None
        mock_subscription.scheduled_change_date = None
        
        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            mock_session.query.return_value.filter.return_value.first.return_value = mock_subscription
            
            # Act
            result = await BillingService.cancel_scheduled_plan_change(store_id)
            
            # Assert
            assert result['success'] is False
            assert 'No scheduled plan change to cancel' in result['message']
    
    @pytest.mark.asyncio
    async def test_get_pending_plan_change_exists(self, monkeypatch):
        """Test PU-008: Get pending change info returns details"""
        # Arrange
        store_id = uuid4()
        starter_plan_id = uuid4()

        period_end = datetime.now(timezone.utc) + timedelta(days=15)

        # Mock subscription with scheduled change
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.plan_id = uuid4()
        mock_subscription.scheduled_plan_id = starter_plan_id
        mock_subscription.scheduled_change_date = period_end
        mock_subscription.pending_cancellation = False  # Explicitly set to False

        # Mock starter plan
        mock_starter_plan = MagicMock()
        mock_starter_plan.name = "Starter"

        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)

            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,
                mock_starter_plan
            ]

            # Act
            result = await BillingService.get_pending_plan_change(store_id)

            # Assert
            assert result is not None
            assert result['type'] == 'downgrade'
            assert result['to_plan_name'] == 'Starter'
            assert result['days_remaining'] >= 0
            assert result['can_cancel'] is True
            assert 'effective_date' in result
    
    @pytest.mark.asyncio
    async def test_get_pending_plan_change_none(self, monkeypatch):
        """Test PU-009: No pending change returns None"""
        # Arrange
        store_id = uuid4()

        # Mock subscription without scheduled change
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.scheduled_plan_id = None
        mock_subscription.scheduled_change_date = None

        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)

            mock_session.query.return_value.filter.return_value.first.return_value = mock_subscription

            # Act
            result = await BillingService.get_pending_plan_change(store_id)

            # Assert
            assert result is None

    @pytest.mark.asyncio
    async def test_get_pending_plan_change_with_pending_cancellation(self, monkeypatch):
        """Test PU-010: Get pending change when cancellation is pending approval"""
        # Arrange
        store_id = uuid4()
        starter_plan_id = uuid4()

        period_end = datetime.now(timezone.utc) + timedelta(days=15)

        # Mock subscription with scheduled change and pending cancellation flag
        mock_subscription = MagicMock()
        mock_subscription.id = uuid4()
        mock_subscription.plan_id = uuid4()
        mock_subscription.scheduled_plan_id = starter_plan_id
        mock_subscription.scheduled_change_date = period_end
        mock_subscription.pending_cancellation = True

        # Mock starter plan
        mock_starter_plan = MagicMock()
        mock_starter_plan.name = "Starter"

        with patch('app.services.billing_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)

            mock_session.query.return_value.filter.return_value.first.side_effect = [
                mock_subscription,
                mock_starter_plan
            ]

            # Act
            result = await BillingService.get_pending_plan_change(store_id)

            # Assert
            assert result is not None
            assert result['type'] == 'downgrade'
            assert result['to_plan_name'] == 'Starter'
            assert result['days_remaining'] >= 0
            assert result['can_cancel'] is False  # Can't cancel when already cancelling
            assert result['cancellation_pending'] is True
            assert 'cancellation_message' in result
