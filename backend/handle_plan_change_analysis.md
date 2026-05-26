# Comprehensive Analysis: handle_plan_change Methods

## Overview

There are TWO different `handle_plan_change` methods in the codebase with different behaviors:

1. **`SubscriptionManagementService.handle_plan_change()`** - Used by webhooks
2. **`SubscriptionSyncService.handle_plan_change()`** - Used by billing callback and sync

## Detailed Comparison

### 1. SubscriptionManagementService.handle_plan_change()

**Location:** `subscription_management_service.py:60-182`

**Called by:**
- `shopify_webhooks.py:172` - When webhook receives new subscription

**Parameters:**
```python
async def handle_plan_change(
    predecessor: Subscription,           # Existing subscription
    new_shopify_data: Dict[str, Any],    # Webhook payload
    store: Store,                        # Store object
    session: Session                     # DB session
) -> Subscription
```

**Current Behavior:**
1. Detects plan from subscription name using `detect_plan_from_name()`
2. Parses period dates (current_period_start/end) from webhook data
3. Falls back to calculated dates if not provided
4. Extracts Shopify subscription ID from `id` field
5. **IMMEDIATELY updates:**
   - `plan_id` = new plan (WRONG for scheduled downgrades!)
   - `shopify_subscription_id` = new ID
   - `status` = "active"
   - `current_period_start/end` = parsed dates
6. **Does NOT:**
   - Check if it's a downgrade
   - Detect timing (immediate vs next_cycle)
   - Set `scheduled_plan_id` for next_cycle downgrades
   - Clear `pending_downgrade` flags

**Problems:**
1. Always updates `plan_id` immediately (ignores scheduled downgrades)
2. Plan detection uses fuzzy match (`%Growth%` matches 67 plans)
3. Doesn't extract ID from `admin_graphql_api_id` field
4. No downgrade detection or timing logic

---

### 2. SubscriptionSyncService.handle_plan_change()

**Location:** `subscription_sync_service.py:404-467`

**Called by:**
- `billing.py:1346` - After callback from Shopify
- `subscription_sync_service.py:192` - During sync

**Parameters:**
```python
async def handle_plan_change(
    subscription,                        # Existing subscription
    new_plan_id: UUID,                   # Already detected plan ID
    new_shopify_data: Dict[str, Any],    # Shopify data
    is_downgrade: bool,                   # Pre-determined downgrade flag
    session: Session                      # DB session
) -> bool
```

**Current Behavior:**
1. Checks if `is_downgrade` is True
2. **If downgrade:**
   - Parses `current_period_start` from Shopify data
   - Compares old period end with new period start
   - Calls `detect_downgrade_timing()` to determine:
     - `"immediate"` - New period starts before old period ends (dev)
     - `"next_cycle"` - New period starts at old period end (prod)
   - **If immediate:**
     - Sets `plan_id = new_plan_id`
     - Clears `scheduled_plan_id = None`
     - Clears `scheduled_change_date = None`
   - **If next_cycle:**
     - Keeps current `plan_id`
     - Sets `scheduled_plan_id = new_plan_id`
     - Sets `scheduled_change_date = current_period_end`
3. **If upgrade:**
   - Sets `plan_id = new_plan_id` (always immediate)
4. Always clears `pending_downgrade = False`

**Advantages:**
1. Proper downgrade detection
2. Timing detection (immediate vs next_cycle)
3. Correct handling of scheduled downgrades
4. Clears pending flags

---

## Key Differences Summary

| Aspect | SubscriptionManagementService | SubscriptionSyncService |
|--------|------------------------------|-------------------------|
| **Plan Detection** | Yes (internal) | No (passed as parameter) |
| **Downgrade Detection** | No | Yes (via `is_downgrade` param) |
| **Timing Detection** | No | Yes (`detect_downgrade_timing()`) |
| **Scheduled Fields** | Ignores | Sets correctly |
| **Pending Flags** | Doesn't clear | Clears `pending_downgrade` |
| **Used By** | Webhooks | Callback, Sync |

---

## Required Changes to SubscriptionManagementService.handle_plan_change()

### Change 1: Fix shopify_subscription_id Extraction

**Current:**
```python
shopify_subscription_id = new_shopify_data.get("id", "")
```

**Required:**
```python
# Support both field names
shopify_subscription_id = new_shopify_data.get("id", "")
if not shopify_subscription_id:
    shopify_subscription_id = new_shopify_data.get("admin_graphql_api_id", "")
if shopify_subscription_id.startswith("gid://shopify/AppSubscription/"):
    shopify_subscription_id = shopify_subscription_id.replace("gid://shopify/AppSubscription/", "")
```

### Change 2: Fix Plan Detection

**Current:**
```python
Plan.name.ilike(f"%{plan_identifier}%")  # Matches 67 plans!
```

**Required:**
```python
Plan.name.ilike(plan_identifier)  # Exact match
```

### Change 3: Add Downgrade Detection

**Required:**
```python
# After detecting new_plan, determine if it's a downgrade
is_downgrade = False
if new_plan and predecessor.plan_id != new_plan.id:
    old_plan = session.query(Plan).filter(Plan.id == predecessor.plan_id).first()
    if old_plan and new_plan.price_monthly < old_plan.price_monthly:
        is_downgrade = True
```

### Change 4: Add Timing Detection for Downgrades

**Required:**
```python
if is_downgrade:
    # Parse period dates
    old_period_end = predecessor.current_period_end
    new_period_start = None
    
    # Try to get from webhook data
    if "current_period_start" in new_shopify_data:
        # Parse it
        pass
    else:
        # Use created_at as fallback
        created_at = new_shopify_data.get("created_at")
        if created_at:
            new_period_start = parse(created_at)
    
    # Detect timing
    timing = detect_downgrade_timing(old_period_end, new_period_start)
    
    if timing == "immediate":
        predecessor.plan_id = new_plan.id
        predecessor.scheduled_plan_id = None
        predecessor.scheduled_change_date = None
    elif timing == "next_cycle":
        predecessor.scheduled_plan_id = new_plan.id
        predecessor.scheduled_change_date = predecessor.current_period_end
        # Don't change plan_id yet!
```

### Change 5: Handle Billing Cycle Dates

**Required:**
```python
# Use created_at as fallback for current_period_start
created_at = new_shopify_data.get("created_at")
if created_at:
    current_period_start = parse(created_at)
else:
    current_period_start = datetime.now(timezone.utc)

# Calculate current_period_end based on interval
interval = new_shopify_data.get("interval", "every_30_days")
if interval == "every_30_days":
    current_period_end = current_period_start + timedelta(days=30)
elif interval == "every_365_days":
    current_period_end = current_period_start + timedelta(days=365)
# etc.
```

### Change 6: Clear Pending Flags

**Required:**
```python
predecessor.pending_downgrade = False
predecessor.pending_downgrade_plan_id = None
predecessor.pending_downgrade_created_at = None
```

---

## Implementation Strategy

### Option A: Modify SubscriptionManagementService.handle_plan_change()

**Pros:**
- Keeps webhook handling in one place
- Minimal changes to call sites

**Cons:**
- Duplicates logic from SubscriptionSyncService
- Two similar methods still exist

### Option B: Consolidate into Single Method

**Pros:**
- Single source of truth
- Consistent behavior

**Cons:**
- More refactoring required
- Need to update all call sites

### Option C: Have Management Service Call Sync Service

**Pros:**
- Reuses existing logic
- Clear separation of concerns

**Cons:**
- Method signatures differ
- Need to adapt parameters

---

## Recommended Approach: Option A (Modify Management Service)

Modify `SubscriptionManagementService.handle_plan_change()` to:

1. Extract Shopify ID from both `id` and `admin_graphql_api_id`
2. Use exact match for plan detection
3. Detect if it's a downgrade by comparing plan prices
4. Detect timing (immediate vs next_cycle) using period dates
5. Use `created_at` as fallback for period start
6. Calculate period end based on interval
7. Handle immediate vs next_cycle appropriately
8. Clear pending downgrade flags
9. Update all relevant fields

This provides the most targeted fix with minimal risk.
