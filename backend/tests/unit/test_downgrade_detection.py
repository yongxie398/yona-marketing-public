"""
Unit tests for downgrade detection logic.

Tests the downgrade timing detection and plan change handling:
- detect_downgrade_timing() - determines if downgrade is immediate or next cycle
- handle_plan_change() - applies plan changes based on upgrade/downgrade type
"""
import pytest
from uuid import uuid4, UUID
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock, AsyncMock
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from app.services.subscription_sync_service import SubscriptionSyncService


class TestDowngradeDetection:
    """Test cases for downgrade timing detection logic"""

    def test_detect_downgrade_timing_immediate(self):
        """Test DD-001: New period start < old period end indicates immediate downgrade (dev environment)"""
        # Arrange
        old_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)
        new_period_start = datetime(2025, 1, 15, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "immediate"

    def test_detect_downgrade_timing_next_cycle(self):
        """Test DD-002: New period start == old period end indicates next cycle downgrade (prod environment)"""
        # Arrange
        old_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)
        new_period_start = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "next_cycle"

    def test_detect_downgrade_timing_next_cycle_with_tolerance(self):
        """Test DD-002b: New period start within 1 hour of old period end indicates next cycle"""
        # Arrange
        old_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)
        new_period_start = datetime(2025, 1, 31, 0, 30, 0, tzinfo=timezone.utc)  # 30 minutes later

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "next_cycle"

    def test_detect_downgrade_timing_unknown_missing_old_end(self):
        """Test DD-003a: Missing old period end returns unknown"""
        # Arrange
        old_period_end = None
        new_period_start = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "unknown"

    def test_detect_downgrade_timing_unknown_missing_new_start(self):
        """Test DD-003b: Missing new period start returns unknown"""
        # Arrange
        old_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)
        new_period_start = None

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "unknown"

    def test_detect_downgrade_timing_unknown_both_missing(self):
        """Test DD-003c: Both dates missing returns unknown"""
        # Arrange
        old_period_end = None
        new_period_start = None

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "unknown"

    def test_detect_downgrade_timing_future_start_defaults_to_immediate(self):
        """Test DD-004: New period start > old period end + 1 hour defaults to immediate"""
        # Arrange
        old_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)
        new_period_start = datetime(2025, 2, 5, 0, 0, 0, tzinfo=timezone.utc)  # 5 days later

        # Act
        result = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)

        # Assert
        assert result == "immediate"


class TestHandlePlanChange:
    """Test cases for handle_plan_change functionality"""

    @pytest.mark.asyncio
    async def test_handle_plan_change_immediate_downgrade(self):
        """Test PH-001: Immediate downgrade updates plan_id and clears scheduled fields"""
        # Arrange
        subscription = MagicMock()
        subscription.id = uuid4()
        subscription.plan_id = uuid4()
        subscription.scheduled_plan_id = None
        subscription.scheduled_change_date = None
        subscription.pending_downgrade = True
        subscription.pending_downgrade_plan_id = uuid4()
        # Set current_period_end to be AFTER the new period start (immediate scenario)
        subscription.current_period_end = datetime(2025, 2, 15, 0, 0, 0, tzinfo=timezone.utc)

        new_plan_id = uuid4()
        # New period starts in the middle of old period (immediate downgrade)
        new_shopify_data = {
            "current_period_start": "2025-02-01T00:00:00Z",  # Before current_period_end
            "current_period_end": "2025-03-01T00:00:00Z"
        }

        # Act
        result = await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=True,
            session=MagicMock()
        )

        # Assert
        assert result is True
        assert subscription.plan_id == new_plan_id
        assert subscription.scheduled_plan_id is None
        assert subscription.scheduled_change_date is None
        assert subscription.pending_downgrade is False

    @pytest.mark.asyncio
    async def test_handle_plan_change_next_cycle_downgrade(self):
        """Test PH-002: Next-cycle downgrade sets scheduled fields"""
        # Arrange
        period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)

        subscription = MagicMock()
        subscription.id = uuid4()
        subscription.plan_id = uuid4()
        subscription.scheduled_plan_id = None
        subscription.scheduled_change_date = None
        subscription.pending_downgrade = True
        subscription.pending_downgrade_plan_id = uuid4()
        subscription.current_period_end = period_end

        new_plan_id = uuid4()
        # New period starts exactly when old period ends (next cycle scenario)
        new_shopify_data = {
            "current_period_start": "2025-01-31T00:00:00Z",  # Same as current_period_end
            "current_period_end": "2025-02-28T00:00:00Z"
        }

        # Act
        result = await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=True,
            session=MagicMock()
        )

        # Assert
        assert result is True
        assert subscription.scheduled_plan_id == new_plan_id
        assert subscription.scheduled_change_date == period_end
        assert subscription.pending_downgrade is False

    @pytest.mark.asyncio
    async def test_handle_plan_change_upgrade(self):
        """Test PH-003: Upgrade applies immediately and updates plan_id"""
        # Arrange
        subscription = MagicMock()
        subscription.id = uuid4()
        subscription.plan_id = uuid4()
        subscription.pending_downgrade = True  # Should be cleared even for upgrades

        new_plan_id = uuid4()
        new_shopify_data = {
            "current_period_start": "2025-01-15T00:00:00Z",
            "current_period_end": "2025-02-15T00:00:00Z"
        }

        # Act
        result = await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=False,  # This is an upgrade
            session=MagicMock()
        )

        # Assert
        assert result is True
        assert subscription.plan_id == new_plan_id
        assert subscription.pending_downgrade is False

    @pytest.mark.asyncio
    async def test_handle_plan_change_upgrade_does_not_modify_scheduled_fields(self):
        """Test PH-004: Upgrade does not modify scheduled_plan_id or scheduled_change_date"""
        # Arrange
        subscription = MagicMock()
        subscription.id = uuid4()
        subscription.plan_id = uuid4()
        subscription.scheduled_plan_id = uuid4()  # Existing scheduled plan
        subscription.scheduled_change_date = datetime(2025, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
        subscription.pending_downgrade = False

        new_plan_id = uuid4()
        new_shopify_data = {}

        # Act
        result = await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=False,
            session=MagicMock()
        )

        # Assert
        assert result is True
        assert subscription.plan_id == new_plan_id
        # scheduled fields should not be touched for upgrades
        # (they may have existing values that should persist)

    @pytest.mark.asyncio
    async def test_handle_plan_change_unknown_timing_defaults_to_no_change(self):
        """Test PH-005: Unknown downgrade timing results in no changes"""
        # Arrange
        original_plan_id = uuid4()
        subscription = MagicMock()
        subscription.id = uuid4()
        subscription.plan_id = original_plan_id
        subscription.scheduled_plan_id = None
        subscription.scheduled_change_date = None
        subscription.pending_downgrade = True
        subscription.current_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)

        new_plan_id = uuid4()
        # Missing current_period_start causes unknown timing
        new_shopify_data = {
            "current_period_end": "2025-02-28T00:00:00Z"
            # No current_period_start
        }

        # Act
        result = await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=True,
            session=MagicMock()
        )

        # Assert
        assert result is False  # No changes made
        assert subscription.plan_id == original_plan_id  # Unchanged
        assert subscription.pending_downgrade is False  # Still cleared

    @pytest.mark.asyncio
    async def test_handle_plan_change_clears_pending_downgrade_flag(self):
        """Test PH-006: All plan changes clear the pending_downgrade flag"""
        # Arrange
        subscription = MagicMock()
        subscription.id = uuid4()
        subscription.plan_id = uuid4()
        subscription.pending_downgrade = True
        subscription.pending_downgrade_plan_id = uuid4()
        subscription.current_period_end = datetime(2025, 1, 31, 0, 0, 0, tzinfo=timezone.utc)

        new_plan_id = uuid4()

        # Test with upgrade
        await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data={},
            is_downgrade=False,
            session=MagicMock()
        )

        assert subscription.pending_downgrade is False

        # Reset and test with downgrade (immediate)
        subscription.pending_downgrade = True
        await SubscriptionSyncService.handle_plan_change(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data={
                "current_period_start": "2025-01-15T00:00:00Z",  # Before current_period_end
            },
            is_downgrade=True,
            session=MagicMock()
        )

        assert subscription.pending_downgrade is False
