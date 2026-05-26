"""
Test Suite for Simplified Deduplication Logic

This test suite validates the simplified deduplication mechanism where:
- Fresh events supersede previous campaigns (same group)
- Higher priority events supersede lower priority campaigns
- Post-purchase campaigns are independent

Run with: pytest tests/test_simplified_deduplication.py -v
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from uuid import uuid4, UUID
from unittest.mock import Mock, AsyncMock, patch

from app.services.campaign_supersede_service import (
    campaign_supersede_service,
    CampaignSupersedeService
)


class TestEventGrouping:
    """Test event type grouping logic"""
    
    def test_cart_group_events(self):
        """Cart group should include add_to_cart, cart_updated, cart_created"""
        cart_events = {"add_to_cart", "cart_updated", "cart_created"}
        
        for event in cart_events:
            group = campaign_supersede_service.get_event_group(event)
            assert group == "cart", f"{event} should be in 'cart' group"
    
    def test_checkout_group_events(self):
        """Checkout group should include checkout_started, checkout_updated"""
        checkout_events = {"checkout_started", "checkout_updated", "checkout_created"}
        
        for event in checkout_events:
            group = campaign_supersede_service.get_event_group(event)
            assert group == "checkout", f"{event} should be in 'checkout' group"
    
    def test_browse_group_events(self):
        """Browse group should include product_view events"""
        browse_events = {"product_view", "product_viewed"}
        
        for event in browse_events:
            group = campaign_supersede_service.get_event_group(event)
            assert group == "browse", f"{event} should be in 'browse' group"
    
    def test_unknown_event_group(self):
        """Unknown events should return 'unknown' group"""
        group = campaign_supersede_service.get_event_group("unknown_event")
        assert group == "unknown"


class TestCampaignMapping:
    """Test event to campaign type mapping"""
    
    def test_cart_events_map_to_cart_abandonment(self):
        """Cart events should map to cart_abandonment campaign"""
        cart_events = ["add_to_cart", "cart_updated", "cart_created"]
        
        for event in cart_events:
            campaign = campaign_supersede_service.get_campaign_type_for_event(event)
            assert campaign == "cart_abandonment"
    
    def test_checkout_events_map_to_checkout_abandonment(self):
        """Checkout events should map to checkout_abandonment campaign"""
        checkout_events = ["checkout_started", "checkout_updated", "checkout_created"]
        
        for event in checkout_events:
            campaign = campaign_supersede_service.get_campaign_type_for_event(event)
            assert campaign == "checkout_abandonment"
    
    def test_purchase_events_map_to_post_purchase(self):
        """Purchase events should map to post_purchase campaign"""
        purchase_events = ["purchase_completed", "order_created"]
        
        for event in purchase_events:
            campaign = campaign_supersede_service.get_campaign_type_for_event(event)
            assert campaign == "post_purchase"


class TestSupersedingRules:
    """Test campaign superseding logic"""
    
    def test_same_group_superseding(self):
        """Same group events should supersede each other"""
        # add_to_cart should supersede cart_abandonment
        should_supersede = campaign_supersede_service.should_supersede(
            "add_to_cart", "cart_abandonment"
        )
        assert should_supersede is True
        
        # cart_updated should also supersede cart_abandonment
        should_supersede = campaign_supersede_service.should_supersede(
            "cart_updated", "cart_abandonment"
        )
        assert should_supersede is True
    
    def test_higher_priority_superseding(self):
        """Higher priority events should supersede lower priority campaigns"""
        # checkout_started should supersede cart_abandonment
        should_supersede = campaign_supersede_service.should_supersede(
            "checkout_started", "cart_abandonment"
        )
        assert should_supersede is True
        
        # purchase_completed should supersede cart_abandonment
        should_supersede = campaign_supersede_service.should_supersede(
            "purchase_completed", "cart_abandonment"
        )
        assert should_supersede is True
    
    def test_lower_priority_not_superseding(self):
        """Lower priority events should NOT supersede higher priority campaigns"""
        # cart events should NOT supersede checkout_abandonment
        should_supersede = campaign_supersede_service.should_supersede(
            "add_to_cart", "checkout_abandonment"
        )
        assert should_supersede is False
    
    def test_browse_not_superseding_anything(self):
        """Browse events should not supersede any campaigns"""
        # product_view should not supersede cart_abandonment
        should_supersede = campaign_supersede_service.should_supersede(
            "product_view", "cart_abandonment"
        )
        assert should_supersede is False


class TestSupersedeMap:
    """Test the SUPERSEDE_MAP configuration"""
    
    def test_cart_events_cancel_cart_abandonment(self):
        """Cart events should cancel cart_abandonment campaigns"""
        cart_events = ["add_to_cart", "cart_updated", "cart_created"]
        
        for event in cart_events:
            cancelled = campaign_supersede_service.SUPERSEDE_MAP.get(event, set())
            assert "cart_abandonment" in cancelled
    
    def test_checkout_events_cancel_cart_and_browse(self):
        """Checkout events should cancel cart, browse, AND previous checkout abandonment"""
        checkout_events = ["checkout_started", "checkout_updated", "checkout_created"]
        
        for event in checkout_events:
            cancelled = campaign_supersede_service.SUPERSEDE_MAP.get(event, set())
            assert "cart_abandonment" in cancelled
            assert "checkout_abandonment" in cancelled, f"{event} should cancel checkout_abandonment"
            assert "browse_abandonment" in cancelled
    
    def test_purchase_cancels_all_abandonment(self):
        """Purchase events should cancel all abandonment campaigns"""
        purchase_events = ["purchase_completed", "order_created"]
        
        for event in purchase_events:
            cancelled = campaign_supersede_service.SUPERSEDE_MAP.get(event, set())
            assert "cart_abandonment" in cancelled
            assert "checkout_abandonment" in cancelled
            assert "browse_abandonment" in cancelled
    
    def test_cart_events_cancel_browse_abandonment(self):
        """Cart events should cancel browse_abandonment (higher priority > lower priority)"""
        cart_events = ["add_to_cart", "cart_updated", "cart_created"]
        
        for event in cart_events:
            cancelled = campaign_supersede_service.SUPERSEDE_MAP.get(event, set())
            assert "browse_abandonment" in cancelled, f"{event} should cancel browse_abandonment"
    
    def test_browse_events_cancel_browse_abandonment(self):
        """Browse events should cancel browse_abandonment (same group - fresh wins)"""
        browse_events = ["product_view", "product_viewed"]
        
        for event in browse_events:
            cancelled = campaign_supersede_service.SUPERSEDE_MAP.get(event, set())
            assert "browse_abandonment" in cancelled, f"{event} should cancel browse_abandonment"


class TestAsyncSuperseding:
    """Test async superseding operations"""
    
    @pytest.mark.asyncio
    async def test_handle_event_superseding_with_no_campaigns(self):
        """Test superseding when no pending campaigns exist"""
        # Mock db_service.cancel_pending_campaigns to return 0 (no campaigns cancelled)
        with patch('app.services.campaign_supersede_service.db_service.cancel_pending_campaigns', return_value=0):
            result = await campaign_supersede_service.handle_event_superseding(
                event_type="add_to_cart",
                customer_id=uuid4(),
                store_id=uuid4()
            )
            
            assert result["cancelled_count"] == 0
            assert result["event_type"] == "add_to_cart"
    
    @pytest.mark.asyncio
    async def test_handle_event_superseding_cancels_same_group(self):
        """Test that same-group campaigns are cancelled"""
        # Mock db_service.cancel_pending_campaigns to return 1 (one campaign cancelled)
        with patch('app.services.campaign_supersede_service.db_service.cancel_pending_campaigns', return_value=1):
            result = await campaign_supersede_service.handle_event_superseding(
                event_type="add_to_cart",
                customer_id=uuid4(),
                store_id=uuid4()
            )
            
            assert result["cancelled_count"] == 1
            assert "cart_abandonment" in result["cancelled_types"]


class TestEdgeCases:
    """Test edge cases and boundary conditions"""
    
    def test_post_purchase_independent(self):
        """Post-purchase campaigns should not be superseded by abandonment events"""
        # No abandonment event should supersede post_purchase
        abandonment_events = ["add_to_cart", "checkout_started", "product_view"]
        
        for event in abandonment_events:
            should_supersede = campaign_supersede_service.should_supersede(
                event, "post_purchase"
            )
            # Post-purchase has same priority as purchase, so only same group would supersede
            # But abandonment events are not in the purchase group
            assert should_supersede is False
    
    def test_unknown_event_handling(self):
        """Unknown events should not cause errors"""
        campaign = campaign_supersede_service.get_campaign_type_for_event("unknown_event")
        assert campaign == "unknown"
        
        group = campaign_supersede_service.get_event_group("unknown_event")
        assert group == "unknown"


class TestIntegrationScenarios:
    """Test real-world integration scenarios"""
    
    def test_rapid_cart_events_scenario(self):
        """Test: Customer adds 5 items rapidly - only last should trigger campaign"""
        events = ["add_to_cart"] * 5
        
        # Each event should supersede the previous cart_abandonment
        for event in events:
            should_supersede = campaign_supersede_service.should_supersede(
                event, "cart_abandonment"
            )
            assert should_supersede is True
    
    def test_cart_to_checkout_funnel(self):
        """Test: Cart → Checkout → Purchase progression"""
        # Cart event creates cart_abandonment
        assert campaign_supersede_service.get_campaign_type_for_event("add_to_cart") == "cart_abandonment"
        
        # Checkout supersedes cart
        should_supersede = campaign_supersede_service.should_supersede(
            "checkout_started", "cart_abandonment"
        )
        assert should_supersede is True
        
        # Purchase supersedes checkout
        should_supersede = campaign_supersede_service.should_supersede(
            "purchase_completed", "checkout_abandonment"
        )
        assert should_supersede is True
    
    def test_return_after_abandonment(self):
        """Test: Customer returns after 3 hours - campaign should refresh"""
        # Initial cart event
        assert campaign_supersede_service.should_supersede("add_to_cart", "cart_abandonment") is True
        
        # Return event (3 hours later) - should still supersede
        assert campaign_supersede_service.should_supersede("add_to_cart", "cart_abandonment") is True
    
    def test_checkout_abandonment_superseding(self):
        """Test: Multiple checkout events should supersede each other"""
        # First checkout_started creates checkout_abandonment
        # Second checkout_started should supersede the first
        should_supersede = campaign_supersede_service.should_supersede(
            "checkout_started", "checkout_abandonment"
        )
        assert should_supersede is True, "checkout_started should supersede checkout_abandonment"
        
        # Verify the SUPERSEDE_MAP includes checkout_abandonment
        cancelled = campaign_supersede_service.SUPERSEDE_MAP.get("checkout_started", set())
        assert "checkout_abandonment" in cancelled


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
