# Campaign Cancellation/Superseding Logic Fix Plan

## Problem Statement
When a customer progresses through the purchase funnel (add_to_cart → checkout_started → purchase_completed), the system schedules multiple abandonment campaigns but does NOT cancel the lower-intent campaigns when a higher-intent event occurs. This results in customers receiving conflicting emails (e.g., both cart_abandonment and checkout_abandonment).

## Current Behavior vs Expected Behavior

| Customer Action | Current Behavior | Expected Behavior |
|-----------------|------------------|-------------------|
| Add to cart → Enter checkout | Both cart_abandonment and checkout_abandonment emails sent | cart_abandonment cancelled, only checkout_abandonment sent |
| Enter checkout → Complete purchase | Abandonment emails may still be sent | All abandonment campaigns cancelled |
| Add to cart → Complete purchase (bypass checkout) | cart_abandonment email sent | cart_abandonment cancelled |

## Campaign Priority Hierarchy

```
purchase_completed (Priority 5) - Cancels ALL abandonment campaigns
    ↓
checkout_started (Priority 4) - Cancels cart_abandonment, browse_abandonment
    ↓
add_to_cart (Priority 3) - Cancels browse_abandonment
    ↓
product_view (Priority 2) - Lowest priority
```

## Implementation Steps

---

### Step 1: Add Database Method to Cancel Pending Campaigns

**File:** `backend/app/services/database_service.py`

**Action:** Add a new method `cancel_pending_campaigns()` to cancel campaigns by customer, store, and campaign type(s).

**Code to Add:**
```python
async def cancel_pending_campaigns(
    self,
    customer_id: UUID,
    store_id: UUID,
    campaign_types: List[str],
    reason: str = "Superseded by higher intent event"
) -> int:
    """
    Cancel pending campaigns for a customer.
    
    Args:
        customer_id: The customer UUID
        store_id: The store UUID
        campaign_types: List of campaign types to cancel (e.g., ['cart_abandonment', 'browse_abandonment'])
        reason: Reason for cancellation
        
    Returns:
        Number of campaigns cancelled
    """
    with Session(engine) as session:
        # Build the IN clause for campaign types
        campaign_types_str = ', '.join([f"'{ct}'" for ct in campaign_types])
        
        result = session.execute(
            text(f"""
                UPDATE campaign_execution 
                SET status = 'cancelled',
                    error_message = :reason,
                    updated_at = NOW()
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND campaign_type IN ({campaign_types_str})
                AND status = 'pending'
                RETURNING id
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id),
                "reason": reason
            }
        )
        
        cancelled_ids = result.fetchall()
        session.commit()
        
        return len(cancelled_ids)
```

---

### Step 2: Create Campaign Superseding Service

**File:** `backend/app/services/campaign_supersede_service.py` (New File)

**Action:** Create a new service to handle campaign superseding logic.

**Code:**
```python
"""
Campaign Superseding Service

Handles cancellation of lower-priority campaigns when higher-intent events occur.
This prevents customers from receiving conflicting abandonment emails.
"""

from typing import Dict, List
from uuid import UUID
import logging

from app.services.database_service import db_service

logger = logging.getLogger(__name__)


class CampaignSupersedeService:
    """
    Manages campaign priority and cancellation logic.
    
    Campaign Priority (higher number = higher priority):
    - purchase_completed: 5 (cancels all abandonment campaigns)
    - checkout_started: 4 (cancels cart_abandonment, browse_abandonment)
    - add_to_cart: 3 (cancels browse_abandonment)
    - product_view: 2 (lowest priority)
    """
    
    # Campaign priority mapping
    CAMPAIGN_PRIORITY = {
        "purchase_completed": 5,
        "post_purchase_follow_up": 5,  # Same as purchase_completed
        "checkout_abandonment": 4,
        "cart_abandonment": 3,
        "browse_abandonment": 2,
        "repeat_purchase_reminder": 1,
    }
    
    # Which campaigns to cancel when a higher-priority event occurs
    SUPERSEDE_MAP = {
        "checkout_started": ["cart_abandonment", "browse_abandonment"],
        "purchase_completed": ["cart_abandonment", "checkout_abandonment", "browse_abandonment"],
        "add_to_cart": ["browse_abandonment"],
    }
    
    async def handle_event_superseding(
        self,
        event_type: str,
        customer_id: UUID,
        store_id: UUID
    ) -> Dict:
        """
        Cancel lower-priority campaigns when a higher-intent event occurs.
        
        Args:
            event_type: The event type (e.g., 'checkout_started', 'purchase_completed')
            customer_id: The customer UUID
            store_id: The store UUID
            
        Returns:
            Dict with cancellation results
        """
        # Check if this event should trigger any cancellations
        campaigns_to_cancel = self.SUPERSEDE_MAP.get(event_type, [])
        
        if not campaigns_to_cancel:
            return {
                "event_type": event_type,
                "cancelled_count": 0,
                "reason": "No campaigns to cancel for this event type"
            }
        
        # Cancel the campaigns
        try:
            cancelled_count = await db_service.cancel_pending_campaigns(
                customer_id=customer_id,
                store_id=store_id,
                campaign_types=campaigns_to_cancel,
                reason=f"Superseded by {event_type} event"
            )
            
            if cancelled_count > 0:
                logger.info(
                    f"Cancelled {cancelled_count} campaigns for customer {customer_id} "
                    f"due to {event_type} event. Cancelled types: {campaigns_to_cancel}"
                )
            
            return {
                "event_type": event_type,
                "cancelled_count": cancelled_count,
                "cancelled_types": campaigns_to_cancel,
                "reason": f"Superseded by {event_type} event"
            }
            
        except Exception as e:
            logger.error(f"Error cancelling campaigns for {event_type}: {e}")
            return {
                "event_type": event_type,
                "cancelled_count": 0,
                "error": str(e)
            }
    
    def should_supersede(self, new_event_type: str, existing_campaign_type: str) -> bool:
        """
        Check if a new event should supersede an existing campaign.
        
        Args:
            new_event_type: The new event type
            existing_campaign_type: The existing campaign type
            
        Returns:
            True if the new event should supersede the existing campaign
        """
        new_priority = self.CAMPAIGN_PRIORITY.get(new_event_type, 0)
        existing_priority = self.CAMPAIGN_PRIORITY.get(existing_campaign_type, 0)
        
        return new_priority > existing_priority


# Singleton instance
campaign_supersede_service = CampaignSupersedeService()
```

---

### Step 3: Integrate Superseding Logic into Template Trigger Service

**File:** `backend/app/services/template_trigger_service.py`

**Action:** Add campaign cancellation calls when processing higher-intent events.

**Code to Add (at the beginning of process_event_for_template method):**
```python
from app.services.campaign_supersede_service import campaign_supersede_service

async def process_event_for_template(self, event_record) -> Optional[Dict[str, Any]]:
    """
    Process an event and trigger appropriate template if applicable
    """
    event_type = event_record.event_type if hasattr(event_record, 'event_type') else event_record.get('event_type')
    customer_id = event_record.customer_id if hasattr(event_record, 'customer_id') else event_record.get('customer_id')
    store_id = event_record.store_id if hasattr(event_record, 'store_id') else event_record.get('store_id')
    
    # Step 1: Cancel lower-priority campaigns if this is a higher-intent event
    await campaign_supersede_service.handle_event_superseding(
        event_type=event_type,
        customer_id=customer_id,
        store_id=store_id
    )
    
    # ... rest of existing code ...
```

---

### Step 4: Update Campaign Scheduler to Skip Cancelled Campaigns

**File:** `backend/app/services/campaign_scheduler.py`

**Action:** Ensure the scheduler properly handles cancelled campaigns (should already work, but verify).

**Current Query (Line 120-131):**
```python
# Find pending campaigns that are due from campaign_execution table
result = session.execute(
    text("""
        SELECT ce.id, ce.decision_id, ce.context_id, ce.store_id, 
               ce.campaign_type, ce.scheduled_at, ce.status
        FROM campaign_execution ce
        WHERE ce.status = 'pending'
        AND ce.scheduled_at <= :now
        ORDER BY ce.scheduled_at ASC
        LIMIT 100
    """),
    {"now": now}
)
```

**Verification:** The query already filters for `status = 'pending'`, so cancelled campaigns won't be processed. No changes needed here.

---

### Step 5: Add Index for Efficient Campaign Lookup

**File:** `backend/migrations/add_campaign_cancellation_index.sql` (New Migration)

**Action:** Add a composite index for efficient lookup of pending campaigns by customer and store.

**Code:**
```sql
-- Migration: Add index for campaign cancellation lookups
-- This optimizes the query to find pending campaigns for a customer

CREATE INDEX IF NOT EXISTS idx_campaign_execution_customer_store 
ON campaign_execution(customer_id, store_id, status, campaign_type)
WHERE status = 'pending';

COMMENT ON INDEX idx_campaign_execution_customer_store IS 
'Optimizes cancellation queries when higher-intent events occur';
```

---

### Step 6: Write Unit Tests

**File:** `backend/tests/test_campaign_supersede_service.py` (New Test File)

**Test Cases:**

```python
import pytest
from uuid import UUID, uuid4
from app.services.campaign_supersede_service import CampaignSupersedeService

@pytest.fixture
def supersede_service():
    return CampaignSupersedeService()

@pytest.fixture
def test_customer_id():
    return uuid4()

@pytest.fixture
def test_store_id():
    return uuid4()

class TestCampaignSupersedeService:
    
    def test_should_supersede_cart_with_checkout(self, supersede_service):
        """Checkout should supersede cart abandonment"""
        assert supersede_service.should_supersede("checkout_started", "cart_abandonment") == True
    
    def test_should_supersede_cart_with_purchase(self, supersede_service):
        """Purchase should supersede cart abandonment"""
        assert supersede_service.should_supersede("purchase_completed", "cart_abandonment") == True
    
    def test_should_not_supersede_cart_with_browse(self, supersede_service):
        """Browse should NOT supersede cart abandonment"""
        assert supersede_service.should_supersede("product_view", "cart_abandonment") == False
    
    def test_should_not_supersede_same_priority(self, supersede_service):
        """Same priority should not supersede"""
        assert supersede_service.should_supersede("cart_abandonment", "cart_abandonment") == False
    
    def test_supercede_map_checkout_started(self, supersede_service):
        """checkout_started should cancel cart and browse abandonment"""
        campaigns = supersede_service.SUPERSEDE_MAP["checkout_started"]
        assert "cart_abandonment" in campaigns
        assert "browse_abandonment" in campaigns
    
    def test_supercede_map_purchase_completed(self, supersede_service):
        """purchase_completed should cancel all abandonment campaigns"""
        campaigns = supersede_service.SUPERSEDE_MAP["purchase_completed"]
        assert "cart_abandonment" in campaigns
        assert "checkout_abandonment" in campaigns
        assert "browse_abandonment" in campaigns
    
    @pytest.mark.asyncio
    async def test_handle_event_superseding_checkout_started(self, supersede_service, test_customer_id, test_store_id):
        """Test that checkout_started cancels appropriate campaigns"""
        result = await supersede_service.handle_event_superseding(
            event_type="checkout_started",
            customer_id=test_customer_id,
            store_id=test_store_id
        )
        
        assert result["event_type"] == "checkout_started"
        assert "cancelled_types" in result
        assert "cart_abandonment" in result["cancelled_types"]
    
    @pytest.mark.asyncio
    async def test_handle_event_superseding_no_action_needed(self, supersede_service, test_customer_id, test_store_id):
        """Test that product_view doesn't cancel anything"""
        result = await supersede_service.handle_event_superseding(
            event_type="product_view",
            customer_id=test_customer_id,
            store_id=test_store_id
        )
        
        assert result["cancelled_count"] == 0
        assert "No campaigns to cancel" in result["reason"]
```

---

### Step 7: Write Integration Tests

**File:** `backend/tests/integration/test_campaign_cancellation_flow.py` (New Test File)

**Test Scenarios:**

```python
import pytest
from uuid import uuid4
from datetime import datetime, timedelta

@pytest.mark.asyncio
async def test_cart_abandonment_cancelled_on_checkout():
    """
    Test: Customer adds to cart, then enters checkout.
    Expected: cart_abandonment campaign is cancelled, checkout_abandonment is scheduled.
    """
    customer_id = uuid4()
    store_id = uuid4()
    
    # 1. Simulate add_to_cart event
    cart_event = create_test_event("add_to_cart", customer_id, store_id)
    await process_event(cart_event, store_id)
    
    # Verify cart_abandonment campaign is scheduled
    pending_campaigns = await get_pending_campaigns(customer_id, store_id)
    assert len(pending_campaigns) == 1
    assert pending_campaigns[0]["campaign_type"] == "cart_abandonment"
    
    # 2. Simulate checkout_started event
    checkout_event = create_test_event("checkout_started", customer_id, store_id)
    await process_event(checkout_event, store_id)
    
    # 3. Verify cart_abandonment is cancelled
    pending_campaigns = await get_pending_campaigns(customer_id, store_id)
    cart_campaigns = [c for c in pending_campaigns if c["campaign_type"] == "cart_abandonment"]
    assert len(cart_campaigns) == 0, "cart_abandonment should be cancelled"
    
    # 4. Verify checkout_abandonment is scheduled
    checkout_campaigns = [c for c in pending_campaigns if c["campaign_type"] == "checkout_abandonment"]
    assert len(checkout_campaigns) == 1, "checkout_abandonment should be scheduled"


@pytest.mark.asyncio
async def test_all_abandonment_cancelled_on_purchase():
    """
    Test: Customer has multiple pending abandonment campaigns, then completes purchase.
    Expected: All abandonment campaigns are cancelled.
    """
    customer_id = uuid4()
    store_id = uuid4()
    
    # Schedule multiple campaigns
    await schedule_campaign(store_id, customer_id, "browse_abandonment", {})
    await schedule_campaign(store_id, customer_id, "cart_abandonment", {})
    await schedule_campaign(store_id, customer_id, "checkout_abandonment", {})
    
    # Simulate purchase
    purchase_event = create_test_event("purchase_completed", customer_id, store_id)
    await process_event(purchase_event, store_id)
    
    # Verify all abandonment campaigns are cancelled
    pending_campaigns = await get_pending_campaigns(customer_id, store_id)
    abandonment_types = ["cart_abandonment", "checkout_abandonment", "browse_abandonment"]
    
    for campaign in pending_campaigns:
        assert campaign["campaign_type"] not in abandonment_types, \
            f"{campaign['campaign_type']} should be cancelled after purchase"
```

---

## Files to Modify

| File | Action | Lines |
|------|--------|-------|
| `backend/app/services/database_service.py` | Add `cancel_pending_campaigns()` method | New method ~50 lines |
| `backend/app/services/campaign_supersede_service.py` | Create new service | New file ~120 lines |
| `backend/app/services/template_trigger_service.py` | Integrate superseding logic | Add import + 5 lines |
| `backend/migrations/add_campaign_cancellation_index.sql` | Add database index | New file ~10 lines |
| `backend/tests/test_campaign_supersede_service.py` | Unit tests | New file ~80 lines |
| `backend/tests/integration/test_campaign_cancellation_flow.py` | Integration tests | New file ~60 lines |

---

## Rollback Plan

If issues occur:

1. **Revert code changes:**
   - Remove `cancel_pending_campaigns()` from database_service.py
   - Delete campaign_supersede_service.py
   - Remove integration code from template_trigger_service.py

2. **Database rollback:**
   ```sql
   DROP INDEX IF EXISTS idx_campaign_execution_customer_store;
   ```

3. **No data loss:** Campaigns marked as 'cancelled' will remain in that state; no emails will be sent for them.

---

## Success Criteria

- [ ] When `checkout_started` event is processed, any pending `cart_abandonment` campaigns are cancelled
- [ ] When `purchase_completed` event is processed, all pending abandonment campaigns are cancelled
- [ ] Cancelled campaigns are not executed by the scheduler
- [ ] Unit tests pass with >90% coverage
- [ ] Integration tests pass
- [ ] No regression in existing campaign functionality
