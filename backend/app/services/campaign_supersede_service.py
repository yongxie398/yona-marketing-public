"""
Campaign Superseding Service (Simplified)

Handles cancellation of campaigns when newer events occur.
This is the ONLY deduplication mechanism - fresh event always wins.

Simplified Logic:
- Same event group: New event cancels previous campaign
- Higher priority: Higher intent events cancel lower intent campaigns
- Post-purchase: Independent lifecycle (never superseded)
"""

from typing import Dict, List, Set
from uuid import UUID
import logging

from app.services.database_service import db_service

logger = logging.getLogger(__name__)


class CampaignSupersedeService:
    """
    Simplified campaign superseding - fresh event always wins.
    
    Event Groups (same group = same campaign type):
    - cart: add_to_cart, cart_updated → cart_abandonment
    - checkout: checkout_started → checkout_abandonment
    - browse: product_view → browse_abandonment
    - purchase: purchase_completed → post_purchase
    
    Priority (higher = cancels lower):
    - purchase_completed (5): Cancels ALL abandonment campaigns
    - checkout_abandonment (4): Cancels cart, browse
    - cart_abandonment (3): Cancels browse
    - browse_abandonment (2): Lowest
    - post_purchase (1): Independent (never superseded)
    """
    
    # Event type groups - events in same group trigger same campaign type
    EVENT_GROUPS = {
        "cart": {"add_to_cart", "cart_updated", "cart_created"},
        "checkout": {"checkout_started", "checkout_updated", "checkout_created"},
        "browse": {"product_view", "product_viewed"},
        "purchase": {"purchase_completed", "order_created"},
    }
    
    # Campaign type to group mapping
    CAMPAIGN_TO_GROUP = {
        "cart_abandonment": "cart",
        "checkout_abandonment": "checkout",
        "browse_abandonment": "browse",
        "post_purchase": "purchase",
    }
    
    # Event type to campaign type mapping
    EVENT_TO_CAMPAIGN = {
        "add_to_cart": "cart_abandonment",
        "cart_updated": "cart_abandonment",
        "cart_created": "cart_abandonment",
        "checkout_started": "checkout_abandonment",
        "checkout_updated": "checkout_abandonment",
        "checkout_created": "checkout_abandonment",
        "product_view": "browse_abandonment",
        "product_viewed": "browse_abandonment",
        "purchase_completed": "post_purchase",
        "order_created": "post_purchase",
    }
    
    # Campaign priority (higher = cancels lower)
    CAMPAIGN_PRIORITY = {
        "purchase_completed": 5,
        "post_purchase": 5,  # Independent - same priority as purchase
        "checkout_abandonment": 4,
        "cart_abandonment": 3,
        "browse_abandonment": 2,
    }
    
    # Which campaign types to cancel for each event type
    # Key: Event type that triggers cancellation
    # Value: Set of campaign types to cancel
    SUPERSEDE_MAP = {
        # Cart events cancel cart campaigns (same group) AND browse (lower priority)
        # Cart (priority 3) > Browse (priority 2)
        "add_to_cart": {"cart_abandonment", "browse_abandonment"},
        "cart_updated": {"cart_abandonment", "browse_abandonment"},
        "cart_created": {"cart_abandonment", "browse_abandonment"},
        
        # Checkout events cancel cart, browse, AND previous checkout (same group)
        # Checkout (priority 4) > Cart (priority 3) > Browse (priority 2)
        "checkout_started": {"cart_abandonment", "checkout_abandonment", "browse_abandonment"},
        # checkout_updated also cancels checkout_abandonment — each update creates a fresh campaign
        "checkout_updated": {"cart_abandonment", "checkout_abandonment", "browse_abandonment"},
        "checkout_created": {"cart_abandonment", "checkout_abandonment", "browse_abandonment"},
        
        # Purchase events cancel ALL abandonment campaigns AND previous post_purchase
        "purchase_completed": {"cart_abandonment", "checkout_abandonment", "browse_abandonment", "post_purchase"},
        "order_created": {"cart_abandonment", "checkout_abandonment", "browse_abandonment", "post_purchase"},
        
        # Browse events cancel browse campaigns (same group)
        # Ensures fresh product views supersede pending browse_abandonment
        "product_view": {"browse_abandonment"},
        "product_viewed": {"browse_abandonment"},
    }
    
    async def handle_event_superseding(
        self,
        event_type: str,
        customer_id: UUID,
        store_id: UUID
    ) -> Dict:
        """
        Cancel campaigns that should be superseded by this event.
        
        This is the ONLY deduplication mechanism:
        - Same group: New event cancels previous same-group campaign
        - Higher priority: Higher intent events cancel lower intent campaigns
        
        Args:
            event_type: The event type (e.g., 'add_to_cart', 'checkout_started')
            customer_id: The customer UUID
            store_id: The store UUID
            
        Returns:
            Dict with cancellation results
        """
        logger.debug(
            f"Checking campaign superseding for event '{event_type}' "
            f"customer={customer_id}, store={store_id}"
        )
        
        # Get campaigns to cancel for this event type
        campaigns_to_cancel = self.SUPERSEDE_MAP.get(event_type, set())
        
        if not campaigns_to_cancel:
            logger.debug(f"No campaigns to cancel for event type '{event_type}'")
            return {
                "event_type": event_type,
                "cancelled_count": 0,
                "reason": "No campaigns to cancel for this event type"
            }
        
        logger.info(
            f"Superseding campaigns for '{event_type}' event: "
            f"will cancel {campaigns_to_cancel} for customer {customer_id}"
        )
        
        # Cancel the campaigns
        try:
            cancelled_count = await db_service.cancel_pending_campaigns(
                customer_id=customer_id,
                store_id=store_id,
                campaign_types=list(campaigns_to_cancel),
                reason=f"Superseded by {event_type} event"
            )
            
            if cancelled_count > 0:
                logger.info(
                    f"Successfully cancelled {cancelled_count} campaign(s) for customer {customer_id} "
                    f"due to '{event_type}' event. Cancelled types: {campaigns_to_cancel}"
                )
            else:
                logger.debug(
                    f"No pending campaigns to cancel for customer {customer_id} "
                    f"(event: {event_type}, checked types: {campaigns_to_cancel})"
                )
            
            return {
                "event_type": event_type,
                "cancelled_count": cancelled_count,
                "cancelled_types": list(campaigns_to_cancel),
                "reason": f"Superseded by {event_type} event"
            }
            
        except Exception as e:
            logger.error(
                f"Failed to cancel campaigns for '{event_type}' event "
                f"customer={customer_id}, store={store_id}: {e}"
            )
            return {
                "event_type": event_type,
                "cancelled_count": 0,
                "error": str(e)
            }
    
    def get_event_group(self, event_type: str) -> str:
        """Get the event group for an event type."""
        for group, events in self.EVENT_GROUPS.items():
            if event_type in events:
                return group
        return "unknown"
    
    def get_campaign_type_for_event(self, event_type: str) -> str:
        """Get the campaign type that an event triggers."""
        return self.EVENT_TO_CAMPAIGN.get(event_type, "unknown")
    
    def should_supersede(self, new_event_type: str, existing_campaign_type: str) -> bool:
        """
        Check if a new event should supersede an existing campaign.
        
        Args:
            new_event_type: The new event type
            existing_campaign_type: The existing campaign type
            
        Returns:
            True if the new event should supersede the existing campaign
        """
        # Get campaign type for the new event
        new_campaign_type = self.get_campaign_type_for_event(new_event_type)
        
        # Get priorities
        new_priority = self.CAMPAIGN_PRIORITY.get(new_campaign_type, 0)
        existing_priority = self.CAMPAIGN_PRIORITY.get(existing_campaign_type, 0)
        
        # Same group: always supersede (fresh wins)
        new_group = self.get_event_group(new_event_type)
        existing_group = self.CAMPAIGN_TO_GROUP.get(existing_campaign_type, "unknown")
        
        if new_group == existing_group and new_group != "unknown":
            return True
        
        # Higher priority supersedes lower
        return new_priority > existing_priority


# Singleton instance
campaign_supersede_service = CampaignSupersedeService()
