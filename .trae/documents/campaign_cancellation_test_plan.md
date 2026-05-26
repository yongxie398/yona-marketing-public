# Campaign Cancellation Test Plan

## Overview
This test plan verifies that the campaign cancellation/superseding logic works correctly when customers progress through the purchase funnel.

## Database Schema

### campaign_execution Table
```sql
CREATE TABLE campaign_execution (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id UUID NOT NULL REFERENCES ai_decisions(id),
    store_id UUID REFERENCES stores(id),
    customer_id UUID REFERENCES customers(id),
    campaign_type VARCHAR(50) NOT NULL,  -- cart_abandonment, checkout_abandonment, browse_abandonment, etc.
    status VARCHAR(20) NOT NULL DEFAULT 'pending',  -- pending, processing, completed, failed, cancelled
    scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
    executed_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    error_message TEXT,  -- Contains cancellation reason when status='cancelled'
    message_id UUID REFERENCES messages(id),
    context_id UUID REFERENCES ai_contexts(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

### Key Indexes
- `idx_campaign_execution_status` - For scheduler queries
- `idx_campaign_execution_scheduled` - For finding pending campaigns
- `idx_campaign_execution_customer_store` - For cancellation queries (NEW)

## Test Scenarios

---

### Test 1: Cart Abandonment → Checkout (Primary Scenario)

**Objective**: Verify cart_abandonment is cancelled when customer enters checkout

**Steps**:
1. Create test customer and store
2. Trigger `add_to_cart` event
3. Verify `cart_abandonment` campaign is scheduled (status='pending')
4. Trigger `checkout_started` event within 1 hour
5. Verify `cart_abandonment` campaign is cancelled (status='cancelled')
6. Verify `checkout_abandonment` campaign is scheduled (status='pending')

**Expected Database Operations**:
```sql
-- After add_to_cart event
INSERT INTO campaign_execution (decision_id, store_id, customer_id, campaign_type, status, scheduled_at)
VALUES ('dec-1', 'store-1', 'cust-1', 'cart_abandonment', 'pending', NOW() + INTERVAL '1 hour');

-- After checkout_started event
UPDATE campaign_execution 
SET status = 'cancelled', 
    error_message = 'Superseded by state transition: cart_active -> checkout_active',
    updated_at = NOW()
WHERE customer_id = 'cust-1' 
  AND store_id = 'store-1' 
  AND campaign_type IN ('cart_abandonment', 'browse_abandonment')
  AND status = 'pending';
-- Returns: 1 row affected

INSERT INTO campaign_execution (decision_id, store_id, customer_id, campaign_type, status, scheduled_at)
VALUES ('dec-2', 'store-1', 'cust-1', 'checkout_abandonment', 'pending', NOW() + INTERVAL '1 hour');
```

**Verification Query**:
```sql
-- Check final state
SELECT campaign_type, status, error_message 
FROM campaign_execution 
WHERE customer_id = 'cust-1' 
ORDER BY created_at;

-- Expected Results:
-- campaign_type      | status    | error_message
-- -------------------|-----------|------------------------------------------
-- cart_abandonment   | cancelled | Superseded by state transition...
-- checkout_abandonment| pending  | NULL
```

---

### Test 2: Browse Abandonment → Add to Cart

**Objective**: Verify browse_abandonment is cancelled when customer adds to cart

**Steps**:
1. Trigger `product_view` event
2. Verify `browse_abandonment` campaign is scheduled
3. Trigger `add_to_cart` event within 4 hours
4. Verify `browse_abandonment` is cancelled
5. Verify `cart_abandonment` is scheduled

**Expected Database Operations**:
```sql
-- Cancellation query
UPDATE campaign_execution 
SET status = 'cancelled', 
    error_message = 'Superseded by state transition: browsing -> cart_active'
WHERE customer_id = 'cust-1' 
  AND store_id = 'store-1' 
  AND campaign_type IN ('browse_abandonment')
  AND status = 'pending';
-- Returns: 1 row affected
```

---

### Test 3: Multiple Abandonment → Purchase

**Objective**: Verify all abandonment campaigns are cancelled on purchase

**Steps**:
1. Schedule multiple campaigns:
   - `browse_abandonment` (from product_view)
   - `cart_abandonment` (from add_to_cart)
   - `checkout_abandonment` (from checkout_started)
2. Trigger `purchase_completed` event
3. Verify ALL abandonment campaigns are cancelled
4. Verify `post_purchase` campaign is scheduled

**Expected Database Operations**:
```sql
-- Cancellation query for purchase
UPDATE campaign_execution 
SET status = 'cancelled', 
    error_message = 'Superseded by state transition: checkout_active -> purchased'
WHERE customer_id = 'cust-1' 
  AND store_id = 'store-1' 
  AND campaign_type IN ('cart_abandonment', 'checkout_abandonment', 'browse_abandonment')
  AND status = 'pending';
-- Returns: 3 rows affected (all abandonment campaigns)

-- Post-purchase campaign scheduled
INSERT INTO campaign_execution (..., campaign_type, status, scheduled_at)
VALUES (..., 'post_purchase', 'pending', NOW() + INTERVAL '7 days');
```

**Verification Query**:
```sql
SELECT campaign_type, status, COUNT(*) 
FROM campaign_execution 
WHERE customer_id = 'cust-1'
GROUP BY campaign_type, status;

-- Expected Results:
-- campaign_type         | status    | count
-- ----------------------|-----------|-------
-- browse_abandonment    | cancelled | 1
-- cart_abandonment      | cancelled | 1
-- checkout_abandonment  | cancelled | 1
-- post_purchase         | pending   | 1
```

---

### Test 4: State Transition Eligibility

**Objective**: Verify correct campaign eligibility per state

**Test Matrix**:

| Current State | Eligible Campaigns | Ineligible Campaigns |
|---------------|-------------------|---------------------|
| BROWSING | browse_abandonment, re_engagement | cart_abandonment, checkout_abandonment, post_purchase |
| CART_ACTIVE | cart_abandonment, re_engagement | checkout_abandonment, browse_abandonment, post_purchase |
| CHECKOUT_ACTIVE | checkout_abandonment, re_engagement | cart_abandonment, browse_abandonment, post_purchase |
| PURCHASED | post_purchase, browse_abandonment | cart_abandonment, checkout_abandonment, re_engagement |

**Verification**:
```sql
-- Check customer journey state
SELECT current_state, eligible_campaigns, ineligible_campaigns
FROM customer_journey_states
WHERE customer_id = 'cust-1' AND store_id = 'store-1';
```

---

### Test 5: Campaign Priority Order

**Objective**: Verify correct campaign priority when multiple are eligible

**Priority Order** (highest to lowest):
1. purchase_completed
2. post_purchase
3. checkout_abandonment
4. cart_abandonment
5. browse_abandonment
6. re_engagement

**Test**: When in CHECKOUT_ACTIVE state with multiple eligible campaigns, verify `checkout_abandonment` is selected over `cart_abandonment`.

---

### Test 6: Scheduler Behavior with Cancelled Campaigns

**Objective**: Verify scheduler ignores cancelled campaigns

**Steps**:
1. Schedule a campaign
2. Cancel the campaign
3. Run scheduler
4. Verify cancelled campaign is not executed

**Verification Query**:
```sql
-- Scheduler query (should not return cancelled campaigns)
SELECT * FROM campaign_execution 
WHERE status = 'pending' 
  AND scheduled_at <= NOW()
ORDER BY scheduled_at;

-- Cancelled campaigns should NOT appear in results
```

---

### Test 7: Edge Cases

#### 7.1 No Pending Campaigns to Cancel
**Steps**: Trigger checkout_started when no campaigns are pending
**Expected**: Cancellation query returns 0 rows affected, no error

#### 7.2 Duplicate Cancellation Attempt
**Steps**: 
1. Transition CART_ACTIVE → CHECKOUT_ACTIVE (cancels cart_abandonment)
2. Transition CHECKOUT_ACTIVE → PURCHASED (tries to cancel cart_abandonment again)
**Expected**: Second cancellation returns 0 rows (already cancelled), no error

#### 7.3 Campaign Already Executed
**Steps**:
1. Schedule cart_abandonment
2. Wait for execution (status='completed')
3. Trigger checkout_started
**Expected**: Cancellation query only affects 'pending' campaigns, completed campaigns remain

---

## Database Operations Summary

### New Operations Added

1. **cancel_pending_campaigns()** - New method in database_service.py
   ```sql
   UPDATE campaign_execution 
   SET status = 'cancelled', 
       error_message = :reason,
       updated_at = NOW()
   WHERE customer_id = :customer_id 
     AND store_id = :store_id 
     AND campaign_type IN (:campaign_types)
     AND status = 'pending'
   RETURNING id;
   ```

2. **_cancel_superseded_campaigns()** - Called during state transitions
   - Invoked in `process_event_transition()`
   - Cancels campaigns based on state transition rules

### Modified Operations

1. **State Transition Rules** - Added to `_determine_next_state()`:
   - CART_ACTIVE → CHECKOUT_ACTIVE (checkout_started event)
   - CHECKOUT_ACTIVE → PURCHASED (purchase_completed event)

2. **Campaign Eligibility Map** - Updated in `get_campaign_eligibility()`:
   - CHECKOUT_ACTIVE: checkout_abandonment=True, cart_abandonment=False

3. **Campaign Priority** - Updated in `_select_best_campaign()`:
   - Added checkout_abandonment (priority between post_purchase and cart_abandonment)

4. **Delay Configuration** - Added to campaign_scheduler.py:
   - checkout_abandonment: 1 hour delay (configurable)

---

## Test Execution Commands

### Python Test Script
```python
# test_campaign_cancellation.py
import asyncio
from uuid import uuid4
from datetime import datetime, timedelta

async def test_cart_to_checkout_cancellation():
    """Test 1: Cart abandonment cancelled on checkout"""
    customer_id = uuid4()
    store_id = uuid4()
    
    # Step 1: Add to cart
    cart_event = create_test_event("add_to_cart", customer_id, store_id)
    await process_event(cart_event, store_id)
    
    # Verify cart_abandonment scheduled
    pending = await get_pending_campaigns(customer_id, store_id)
    assert len(pending) == 1
    assert pending[0]["campaign_type"] == "cart_abandonment"
    
    # Step 2: Enter checkout
    checkout_event = create_test_event("checkout_started", customer_id, store_id)
    await process_event(checkout_event, store_id)
    
    # Verify cart_abandonment cancelled
    campaigns = await get_campaigns_by_customer(customer_id, store_id)
    cart_campaigns = [c for c in campaigns if c["campaign_type"] == "cart_abandonment"]
    assert len(cart_campaigns) == 1
    assert cart_campaigns[0]["status"] == "cancelled"
    
    # Verify checkout_abandonment scheduled
    checkout_campaigns = [c for c in campaigns if c["campaign_type"] == "checkout_abandonment"]
    assert len(checkout_campaigns) == 1
    assert checkout_campaigns[0]["status"] == "pending"
    
    print("✅ Test 1 passed: Cart abandonment cancelled on checkout")

# Run tests
asyncio.run(test_cart_to_checkout_cancellation())
```

### SQL Verification Queries

```sql
-- Query 1: Check all campaigns for a customer
SELECT 
    ce.id,
    ce.campaign_type,
    ce.status,
    ce.scheduled_at,
    ce.error_message,
    ce.created_at,
    ce.updated_at
FROM campaign_execution ce
WHERE ce.customer_id = :customer_id
ORDER BY ce.created_at DESC;

-- Query 2: Count campaigns by status
SELECT 
    campaign_type,
    status,
    COUNT(*) as count
FROM campaign_execution
WHERE customer_id = :customer_id
GROUP BY campaign_type, status;

-- Query 3: Check cancellation effectiveness
SELECT 
    campaign_type,
    error_message,
    updated_at - created_at as time_to_cancel
FROM campaign_execution
WHERE status = 'cancelled'
  AND customer_id = :customer_id;

-- Query 4: Verify index usage (PostgreSQL)
EXPLAIN ANALYZE
UPDATE campaign_execution 
SET status = 'cancelled', error_message = 'test'
WHERE customer_id = :customer_id 
  AND store_id = :store_id 
  AND campaign_type IN ('cart_abandonment')
  AND status = 'pending';
-- Should show Index Scan using idx_campaign_execution_customer_store
```

---

## Success Criteria

| Test | Criteria | Status |
|------|----------|--------|
| 1 | cart_abandonment cancelled when checkout_started | ⬜ |
| 2 | browse_abandonment cancelled when add_to_cart | ⬜ |
| 3 | All abandonment cancelled on purchase | ⬜ |
| 4 | Correct eligibility per state | ⬜ |
| 5 | Correct priority order | ⬜ |
| 6 | Scheduler ignores cancelled campaigns | ⬜ |
| 7.1 | No error when no campaigns to cancel | ⬜ |
| 7.2 | Duplicate cancellation handled gracefully | ⬜ |
| 7.3 | Completed campaigns not affected | ⬜ |

---

## Rollback Plan

If tests fail:

1. **Revert Database**: No schema changes, only data updates (status='cancelled')
2. **Revert Code**: Remove cancellation logic from state machine
3. **Clean Up**: Delete cancelled campaign records if needed

---

## Expected vs Actual Results Template

| Scenario | Expected Result | Actual Result | Pass/Fail |
|----------|----------------|---------------|-----------|
| Cart → Checkout | cart_abandonment cancelled, checkout_abandonment scheduled | TBD | ⬜ |
| Browse → Cart | browse_abandonment cancelled, cart_abandonment scheduled | TBD | ⬜ |
| Checkout → Purchase | All abandonment cancelled, post_purchase scheduled | TBD | ⬜ |
| Scheduler Query | Only pending campaigns returned | TBD | ⬜ |
