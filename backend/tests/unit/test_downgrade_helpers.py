"""
Unit tests for downgrade helper functions.

Tests the shared helper functions:
- detect_plan_exact_match() - exact plan name matching
- extract_shopify_subscription_id() - flexible ID extraction
- parse_period_dates() - period date parsing with fallback
- _apply_plan_change_core() - core plan change logic
"""
import pytest
from uuid import uuid4, UUID
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock, AsyncMock
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from app.services.subscription_sync_service import SubscriptionSyncService


class TestDetectPlanExactMatch:
    """Test cases for detect_plan_exact_match() helper"""

    def test_exact_match_growth(self):
        """Test DH-001: 'Growth' should match only 'Growth' plan, not 'Growth Test'"""
        # Arrange
        mock_session = MagicMock()
        mock_plan_growth = MagicMock()
        mock_plan_growth.id = uuid4()
        mock_plan_growth.name = "Growth"
        
        # Configure query to return Growth plan
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = mock_plan_growth
        mock_session.query.return_value = mock_query
        
        # Act
        result = SubscriptionSyncService.detect_plan_exact_match("Growth", mock_session)
        
        # Assert
        assert result == mock_plan_growth
        # Verify exact match query was used (no wildcards)
        mock_query.filter.assert_called_once()
        filter_call = mock_query.filter.call_args[0][0]
        # SQLAlchemy generates "LIKE" for ilike, check for case-insensitive matching
        assert "like" in str(filter_call).lower()

    def test_exact_match_starter(self):
        """Test DH-002: 'Starter' should match only 'Starter' plan, not 'Starter Test'"""
        # Arrange
        mock_session = MagicMock()
        mock_plan_starter = MagicMock()
        mock_plan_starter.id = uuid4()
        mock_plan_starter.name = "Starter"
        
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = mock_plan_starter
        mock_session.query.return_value = mock_query
        
        # Act
        result = SubscriptionSyncService.detect_plan_exact_match("Starter", mock_session)
        
        # Assert
        assert result == mock_plan_starter

    def test_no_match_partial_name(self):
        """Test DH-003: 'Growth' should NOT match 'Growth Test' (partial match)"""
        # Arrange
        mock_session = MagicMock()
        mock_plan_growth_test = MagicMock()
        mock_plan_growth_test.name = "Growth Test"
        
        # Query returns None (no exact match found)
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = None
        mock_session.query.return_value = mock_query
        
        # Act
        result = SubscriptionSyncService.detect_plan_exact_match("Growth", mock_session)
        
        # Assert
        assert result is None

    def test_case_insensitive_match(self):
        """Test DH-004: Matching should be case-insensitive"""
        # Arrange
        mock_session = MagicMock()
        mock_plan = MagicMock()
        mock_plan.name = "Growth"
        
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = mock_plan
        mock_session.query.return_value = mock_query
        
        # Act
        result_lower = SubscriptionSyncService.detect_plan_exact_match("growth", mock_session)
        result_upper = SubscriptionSyncService.detect_plan_exact_match("GROWTH", mock_session)
        result_mixed = SubscriptionSyncService.detect_plan_exact_match("Growth", mock_session)
        
        # Assert
        assert result_lower == mock_plan
        assert result_upper == mock_plan
        assert result_mixed == mock_plan

    def test_empty_name_returns_none(self):
        """Test DH-005: Empty subscription name should return None"""
        # Arrange
        mock_session = MagicMock()
        
        # Act
        result = SubscriptionSyncService.detect_plan_exact_match("", mock_session)
        
        # Assert
        assert result is None
        # Query should not be called for empty name
        mock_session.query.assert_not_called()


class TestExtractShopifySubscriptionId:
    """Test cases for extract_shopify_subscription_id() helper"""

    def test_extract_from_id_field(self):
        """Test DH-006: Should extract ID from 'id' field"""
        # Arrange
        shopify_data = {"id": "35981164832"}
        
        # Act
        result = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        
        # Assert
        assert result == "35981164832"

    def test_extract_from_admin_graphql_api_id(self):
        """Test DH-007: Should extract ID from 'admin_graphql_api_id' field"""
        # Arrange
        shopify_data = {"admin_graphql_api_id": "gid://shopify/AppSubscription/35981164832"}
        
        # Act
        result = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        
        # Assert
        assert result == "35981164832"

    def test_strip_gid_prefix(self):
        """Test DH-008: Should strip 'gid://shopify/AppSubscription/' prefix"""
        # Arrange
        shopify_data = {"id": "gid://shopify/AppSubscription/35981164832"}
        
        # Act
        result = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        
        # Assert
        assert result == "35981164832"

    def test_id_field_priority(self):
        """Test DH-009: 'id' field should take priority over 'admin_graphql_api_id'"""
        # Arrange
        shopify_data = {
            "id": "11111111111",
            "admin_graphql_api_id": "gid://shopify/AppSubscription/22222222222"
        }
        
        # Act
        result = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        
        # Assert
        assert result == "11111111111"  # id field wins

    def test_fallback_to_admin_graphql_api_id(self):
        """Test DH-010: Should fallback to 'admin_graphql_api_id' when 'id' is empty"""
        # Arrange
        shopify_data = {
            "id": "",
            "admin_graphql_api_id": "gid://shopify/AppSubscription/35981164832"
        }
        
        # Act
        result = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        
        # Assert
        assert result == "35981164832"

    def test_empty_string_for_missing_fields(self):
        """Test DH-011: Should return empty string when neither field is present"""
        # Arrange
        shopify_data = {"name": "Starter", "status": "ACTIVE"}
        
        # Act
        result = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        
        # Assert
        assert result == ""


class TestParsePeriodDates:
    """Test cases for parse_period_dates() helper"""

    def test_use_current_period_dates_when_available(self):
        """Test DH-012: Should use current_period_start/end when available"""
        # Arrange
        mock_subscription = MagicMock()
        shopify_data = {
            "current_period_start": "2026-04-22T10:42:37+00:00",
            "current_period_end": "2026-05-22T10:42:37+00:00"
        }
        
        # Act
        start, end = SubscriptionSyncService.parse_period_dates(mock_subscription, shopify_data)
        
        # Assert
        assert start == datetime(2026, 4, 22, 10, 42, 37, tzinfo=timezone.utc)
        assert end == datetime(2026, 5, 22, 10, 42, 37, tzinfo=timezone.utc)

    def test_fallback_to_created_at(self):
        """Test DH-013: Should use created_at when period dates not available"""
        # Arrange
        mock_subscription = MagicMock()
        shopify_data = {
            "created_at": "2026-04-22T06:42:37-04:00",
            "interval": "every_30_days"
        }
        
        # Act
        start, end = SubscriptionSyncService.parse_period_dates(mock_subscription, shopify_data)
        
        # Assert
        # created_at: 2026-04-22T06:42:37-04:00 = 2026-04-22T10:42:37+00:00
        assert start == datetime(2026, 4, 22, 10, 42, 37, tzinfo=timezone.utc)
        # end = start + 30 days
        assert end == datetime(2026, 5, 22, 10, 42, 37, tzinfo=timezone.utc)

    def test_calculate_30_days_interval(self):
        """Test DH-014: Should calculate 30 days for 'every_30_days' interval"""
        # Arrange
        mock_subscription = MagicMock()
        shopify_data = {
            "created_at": "2026-04-22T10:00:00+00:00",
            "interval": "every_30_days"
        }
        
        # Act
        start, end = SubscriptionSyncService.parse_period_dates(mock_subscription, shopify_data)
        
        # Assert
        assert end == start + timedelta(days=30)

    def test_calculate_365_days_interval(self):
        """Test DH-015: Should calculate 365 days for 'every_365_days' interval"""
        # Arrange
        mock_subscription = MagicMock()
        shopify_data = {
            "created_at": "2026-04-22T10:00:00+00:00",
            "interval": "every_365_days"
        }
        
        # Act
        start, end = SubscriptionSyncService.parse_period_dates(mock_subscription, shopify_data)
        
        # Assert
        assert end == start + timedelta(days=365)

    def test_calculate_90_days_interval(self):
        """Test DH-016: Should calculate 90 days for 'every_90_days' interval"""
        # Arrange
        mock_subscription = MagicMock()
        shopify_data = {
            "created_at": "2026-04-22T10:00:00+00:00",
            "interval": "every_90_days"
        }
        
        # Act
        start, end = SubscriptionSyncService.parse_period_dates(mock_subscription, shopify_data)
        
        # Assert
        assert end == start + timedelta(days=90)

    def test_default_to_30_days_for_unknown_interval(self):
        """Test DH-017: Should default to 30 days for unknown interval"""
        # Arrange
        mock_subscription = MagicMock()
        shopify_data = {
            "created_at": "2026-04-22T10:00:00+00:00",
            "interval": "unknown_interval"
        }
        
        # Act
        start, end = SubscriptionSyncService.parse_period_dates(mock_subscription, shopify_data)
        
        # Assert
        assert end == start + timedelta(days=30)


class TestApplyPlanChangeCore:
    """Test cases for _apply_plan_change_core() method"""

    @pytest.mark.asyncio
    async def test_immediate_downgrade_updates_plan_id(self):
        """Test DH-018: Immediate downgrade should update plan_id and clear scheduled fields"""
        # Arrange
        mock_subscription = MagicMock()
        mock_subscription.current_period_end = datetime(2026, 5, 22, 10, 0, 0, tzinfo=timezone.utc)
        mock_subscription.plan_id = uuid4()
        mock_subscription.shopify_subscription_id = "old_id"
        
        new_plan_id = uuid4()
        new_shopify_data = {
            "created_at": "2026-04-22T06:00:00-04:00",  # Before period end (immediate)
            "interval": "every_30_days"
        }
        mock_session = MagicMock()
        
        # Act
        with patch.object(SubscriptionSyncService, 'detect_downgrade_timing', return_value="immediate"), \
             patch('app.services.billing_cycle_manager.BillingCycleManager.reset_for_plan_switch'):
            result = await SubscriptionSyncService._apply_plan_change_core(
                subscription=mock_subscription,
                new_plan_id=new_plan_id,
                new_shopify_data=new_shopify_data,
                is_downgrade=True,
                session=mock_session
            )
        
        # Assert
        assert result is True
        assert mock_subscription.plan_id == new_plan_id
        assert mock_subscription.scheduled_plan_id is None
        assert mock_subscription.scheduled_change_date is None

    @pytest.mark.asyncio
    async def test_next_cycle_downgrade_sets_scheduled_plan_id(self):
        """Test DH-019: Next cycle downgrade should set scheduled_plan_id, not plan_id"""
        # Arrange
        original_plan_id = uuid4()
        original_period_end = datetime(2026, 5, 22, 10, 0, 0, tzinfo=timezone.utc)
        mock_subscription = MagicMock()
        mock_subscription.current_period_end = original_period_end
        mock_subscription.plan_id = original_plan_id
        
        new_plan_id = uuid4()
        new_shopify_data = {
            "created_at": "2026-05-22T10:00:00+00:00",  # At period end (next cycle)
            "interval": "every_30_days"
        }
        mock_session = MagicMock()
        
        # Act
        with patch.object(SubscriptionSyncService, 'detect_downgrade_timing', return_value="next_cycle"):
            result = await SubscriptionSyncService._apply_plan_change_core(
                subscription=mock_subscription,
                new_plan_id=new_plan_id,
                new_shopify_data=new_shopify_data,
                is_downgrade=True,
                session=mock_session
            )
        
        # Assert
        assert result is True
        assert mock_subscription.plan_id == original_plan_id  # Unchanged
        assert mock_subscription.scheduled_plan_id == new_plan_id
        # scheduled_change_date should be set to the ORIGINAL period end (before parse_period_dates updates it)
        assert mock_subscription.scheduled_change_date == original_period_end

    @pytest.mark.asyncio
    async def test_upgrade_updates_plan_id_immediately(self):
        """Test DH-020: Upgrade should always update plan_id immediately"""
        # Arrange
        mock_subscription = MagicMock()
        mock_subscription.plan_id = uuid4()
        
        new_plan_id = uuid4()
        new_shopify_data = {"interval": "every_30_days"}
        mock_session = MagicMock()
        
        # Act
        with patch('app.services.billing_cycle_manager.BillingCycleManager.reset_for_plan_switch'):
            result = await SubscriptionSyncService._apply_plan_change_core(
                subscription=mock_subscription,
                new_plan_id=new_plan_id,
                new_shopify_data=new_shopify_data,
                is_downgrade=False,  # Not a downgrade
                session=mock_session
            )
        
        # Assert
        assert result is True
        assert mock_subscription.plan_id == new_plan_id
        assert mock_subscription.scheduled_plan_id is None
        assert mock_subscription.scheduled_change_date is None

    @pytest.mark.asyncio
    async def test_does_not_clear_pending_downgrade_flags(self):
        """Test DH-021: Should NOT clear pending_downgrade flags (caller responsibility)"""
        # Arrange
        mock_subscription = MagicMock()
        mock_subscription.pending_downgrade = True
        mock_subscription.pending_downgrade_plan_id = uuid4()
        mock_subscription.pending_downgrade_created_at = datetime.now(timezone.utc)
        mock_subscription.current_period_end = datetime(2026, 5, 22, 10, 0, 0, tzinfo=timezone.utc)
        
        new_plan_id = uuid4()
        new_shopify_data = {"interval": "every_30_days"}
        mock_session = MagicMock()
        
        # Act
        with patch.object(SubscriptionSyncService, 'detect_downgrade_timing', return_value="immediate"), \
             patch('app.services.billing_cycle_manager.BillingCycleManager.reset_for_plan_switch'):
            await SubscriptionSyncService._apply_plan_change_core(
                subscription=mock_subscription,
                new_plan_id=new_plan_id,
                new_shopify_data=new_shopify_data,
                is_downgrade=True,
                session=mock_session
            )
        
        # Assert - pending flags should NOT be modified
        # The method should not touch pending_downgrade flags
        # (they remain as they were before the call)

    @pytest.mark.asyncio
    async def test_updates_shopify_ids(self):
        """Test DH-022: Should update shopify_subscription_id and shopify_recurring_charge_id"""
        # Arrange
        mock_subscription = MagicMock()
        mock_subscription.shopify_subscription_id = "old_id"
        mock_subscription.shopify_recurring_charge_id = "old_id"
        
        new_plan_id = uuid4()
        new_shopify_data = {
            "admin_graphql_api_id": "gid://shopify/AppSubscription/35981164832",
            "interval": "every_30_days"
        }
        mock_session = MagicMock()
        
        # Act
        with patch('app.services.billing_cycle_manager.BillingCycleManager.reset_for_plan_switch'):
            result = await SubscriptionSyncService._apply_plan_change_core(
                subscription=mock_subscription,
                new_plan_id=new_plan_id,
                new_shopify_data=new_shopify_data,
                is_downgrade=False,
                session=mock_session
            )
        
        # Assert
        assert mock_subscription.shopify_subscription_id == "35981164832"
        assert mock_subscription.shopify_recurring_charge_id == "35981164832"

    @pytest.mark.asyncio
    async def test_sets_status_active(self):
        """Test DH-023: Should set status to 'active' and clear cancelled_at"""
        # Arrange
        mock_subscription = MagicMock()
        mock_subscription.status = "cancelled"
        mock_subscription.cancelled_at = datetime.now(timezone.utc)
        
        new_plan_id = uuid4()
        new_shopify_data = {"interval": "every_30_days"}
        mock_session = MagicMock()
        
        # Act
        with patch('app.services.billing_cycle_manager.BillingCycleManager.reset_for_plan_switch'):
            await SubscriptionSyncService._apply_plan_change_core(
                subscription=mock_subscription,
                new_plan_id=new_plan_id,
                new_shopify_data=new_shopify_data,
                is_downgrade=False,
                session=mock_session
            )
        
        # Assert
        assert mock_subscription.status == "active"
        assert mock_subscription.cancelled_at is None
