# UI Issue Analysis: Scheduled Downgrade Banner Still Showing

## Problem Description
After the downgrade was processed, the UI still shows "Scheduled Downgrade" banner even though:
- Current Plan is already "Starter" (correct)
- The downgrade was immediate (dev environment)

## Root Cause

### Database State
```sql
SELECT plan_id, scheduled_plan_id, scheduled_change_date 
FROM subscriptions 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

**Result:**
- `plan_id` = Starter (4961ace7-8048-49ee-96ef-5255e721e69c) ✅
- `scheduled_plan_id` = Starter (4961ace7-8048-49ee-96ef-5255e721e69c) ❌
- `scheduled_change_date` = 2026-05-22 ❌

### The Issue

The webhook handler at `shopify_webhooks.py:238-239` **always** sets `scheduled_plan_id` when processing a pending downgrade:

```python
# 7. Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id  # <-- Always sets!
    subscription.scheduled_change_date = subscription.current_period_end
    subscription.pending_downgrade = False
```

This overwrites what `_apply_plan_change_core()` correctly set:

**Flow:**
1. `_apply_plan_change_core()` detects "immediate" downgrade
2. Sets: `plan_id = Starter`, `scheduled_plan_id = None` ✅
3. Webhook handler then sets: `scheduled_plan_id = pending_downgrade_plan_id` ❌
4. Result: Both `plan_id` and `scheduled_plan_id` = Starter

### Why UI Shows Banner

The frontend checks:
```javascript
if (subscription.scheduled_plan_id) {
    showScheduledDowngradeBanner();
}
```

Since `scheduled_plan_id` is set (even though it's the same as current plan), the banner shows.

## Solution

The webhook handler should NOT set `scheduled_plan_id` for immediate downgrades. Options:

### Option 1: Check if timing was immediate
```python
# 7. Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    # Only set scheduled fields if not already handled by core logic
    if not subscription.scheduled_plan_id:
        subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
        subscription.scheduled_change_date = subscription.current_period_end
    subscription.pending_downgrade = False
    subscription.pending_downgrade_created_at = None
```

### Option 2: Clear scheduled fields for immediate
```python
# 7. Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    # If plan_id already changed (immediate), don't set scheduled
    if subscription.plan_id != subscription.pending_downgrade_plan_id:
        subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
        subscription.scheduled_change_date = subscription.current_period_end
    else:
        # Immediate downgrade - clear scheduled fields
        subscription.scheduled_plan_id = None
        subscription.scheduled_change_date = None
    subscription.pending_downgrade = False
    subscription.pending_downgrade_created_at = None
```

### Option 3: Move pending logic to core (Recommended)
Move the pending downgrade handling into `_apply_plan_change_core()` so it has access to timing information and can make the correct decision.

## Recommended Fix

**Option 1** is the safest minimal fix:

```python
# In shopify_webhooks.py, line 234-241
# 7. Handle pending downgrade (merchant approved downgrade)
elif subscription.pending_downgrade and status == "active":
    logger.info(f"[WEBHOOK] Processing pending downgrade for subscription {subscription.id}")
    logger.debug(f"[WEBHOOK] Pending downgrade payload: {subscription_data}")
    
    # Only set scheduled fields if core logic hasn't already handled it
    # (Core logic sets scheduled_plan_id=None for immediate downgrades)
    if subscription.scheduled_plan_id is None and subscription.plan_id == subscription.pending_downgrade_plan_id:
        # Immediate downgrade already applied by core logic - don't set scheduled fields
        logger.info(f"[WEBHOOK] Immediate downgrade detected, skipping scheduled fields")
    else:
        # Next cycle downgrade - set scheduled fields
        subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
        subscription.scheduled_change_date = subscription.current_period_end
    
    subscription.pending_downgrade = False
    subscription.pending_downgrade_created_at = None
```

## Immediate Workaround

Run this SQL to fix the current state:

```sql
UPDATE subscriptions
SET 
    scheduled_plan_id = NULL,
    scheduled_change_date = NULL,
    pending_downgrade_plan_id = NULL
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

This will clear the redundant fields and the banner should disappear.
