# Scheduled Downgrade Inspection Plan

## 1. Current State Snapshot (Before Cancellation)

### Store Information
- **Store ID**: `c0bd2655-f86e-4441-bf59-a7080e72f3e5`
- **Domain**: `yona-prod.myshopify.com`
- **Store Status**: `active`
- **Store Paused**: `false`

### Subscription Information
- **Subscription ID**: `fd8efe0a-3564-4112-9f01-da7331c91aee`
- **Current Plan**: Growth (`cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b`)
- **Subscription Status**: `active`
- **Billing Cycle**: `monthly`
- **Current Period**: 2026-04-21 to 2026-05-21
- **Shopify Subscription ID**: `35975627040`
- **Shopify Status**: `cancelled` (Note: This is already showing cancelled in Shopify but our system shows active)

### Scheduled Downgrade Fields (Current State)
| Field | Current Value | Notes |
|-------|--------------|-------|
| `scheduled_plan_id` | `4961ace7-8048-49ee-96ef-5255e721e69c` | Target downgrade plan ID |
| `scheduled_change_date` | `2026-05-21T10:00:00.000Z` | End of current period |
| `pending_downgrade` | `false` | Downgrade is scheduled, not pending approval |
| `pending_downgrade_plan_id` | `4961ace7-8048-49ee-96ef-5255e721e69c` | Same as scheduled_plan_id |
| `pending_downgrade_created_at` | `null` | Not set |

### Key Observations
1. **Inconsistency Detected**: `shopify_status` is `cancelled` but `subscription_status` is `active`
2. **Scheduled Downgrade Active**: Both `scheduled_plan_id` and `pending_downgrade_plan_id` are set to the same plan
3. `pending_downgrade` is `false` - this indicates the downgrade was already approved/scheduled

---

## 2. Code Flow Analysis

### Webhook Handler Entry Point
File: `shopify_webhooks.py` → `handle_subscription_update()` (line 125)

### Flow Steps for Scheduled Downgrade Cancellation

#### Step 1: Initial Processing (lines 137-147)
```python
subscription_data = payload.get("app_subscription", {})
shopify_subscription_id = subscription_data.get("id", "").replace("gid://shopify/AppSubscription/", "")
status = subscription_data.get("status", "").lower()  # Expected: "cancelled"
name = subscription_data.get("name", "")
```

#### Step 2: Store Lookup (lines 148-154)
- Query: `SELECT * FROM stores WHERE domain = 'yona-prod.myshopify.com'`
- Expected: Store found

#### Step 3: Subscription Lookup (lines 156-159)
- Query: `SELECT * FROM subscriptions WHERE shopify_subscription_id = '35975627040'`
- Expected: Subscription found (ID: `fd8efe0a-3564-4112-9f01-da7331c91aee`)

#### Step 4: Plan Change Detection (lines 161-178)
- Since subscription exists and status is "cancelled" (not "active"), this block is SKIPPED

#### Step 5: Pause Case Handling (lines 184-190)
```python
if status == "cancelled" and subscription.status == "pausing":
    subscription.status = "paused"
    session.commit()
```
- Current `subscription.status` = `active` (not "pausing")
- **This block is SKIPPED**

#### Step 6: Subscription Sync (lines 192-210)
```python
await SubscriptionSyncService.sync_from_shopify(
    subscription=subscription,
    shopify_data=shopify_data,
    source="webhook"
)
```
**Expected Database Operations in sync_from_shopify()**:

| Column | Current Value | Expected After Sync | Operation |
|--------|--------------|---------------------|-----------|
| `status` | `active` | `cancelled` | UPDATE |
| `cancelled_at` | `null` | `NOW()` | UPDATE |
| `shopify_status` | `cancelled` | `cancelled` | No change |
| `current_period_end` | `2026-05-21T10:00:00Z` | May update | UPDATE (if changed) |
| `updated_at` | `2026-04-21T03:06:22Z` | `NOW()` | UPDATE |

#### Step 7: Pending Cancellation Check (lines 212-219)
```python
if subscription.pending_cancellation and status == "active":
    subscription.scheduled_plan_id = None
    subscription.scheduled_change_date = None
    subscription.pending_cancellation = False
    subscription.pending_cancellation_created_at = None
```
- `pending_cancellation` = `false`
- `status` = `cancelled` (not "active")
- **This block is SKIPPED**

#### Step 8: Pending Downgrade Check (lines 221-228)
```python
elif subscription.pending_downgrade and status == "active":
    subscription.scheduled_plan_id = subscription.pending_downgrade_plan_id
    subscription.scheduled_change_date = subscription.current_period_end
    subscription.pending_downgrade = False
    subscription.pending_downgrade_created_at = None
```
- `pending_downgrade` = `false`
- `status` = `cancelled` (not "active")
- **This block is SKIPPED**

#### Step 9: Store Pause Status Update (lines 230-237)
```python
if status == "active":
    store.paused = False
elif status in ["frozen", "cancelled", "expired"]:
    store.paused = True
```
- `status` = `cancelled`
- **Expected**: `store.paused = true`

| Column | Current Value | Expected After | Operation |
|--------|--------------|----------------|-----------|
| `stores.paused` | `false` | `true` | UPDATE |

#### Step 10: Final Subscription Update (line 239)
```python
subscription.updated_at = datetime.now(timezone.utc)
```

#### Step 11: Commit (lines 241-247)
```python
session.commit()
```

---

## 3. Expected Database Operations Summary

### subscriptions Table
| Column | Before | After | Changed |
|--------|--------|-------|---------|
| `id` | `fd8efe0a-3564-4112-9f01-da7331c91aee` | Same | No |
| `store_id` | `c0bd2655-f86e-4441-bf59-a7080e72f3e5` | Same | No |
| `plan_id` | `cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b` | Same | No |
| `status` | `active` | `cancelled` | **YES** |
| `billing_cycle` | `monthly` | Same | No |
| `current_period_start` | `2026-04-21T10:00:00Z` | Same | No |
| `current_period_end` | `2026-05-21T10:00:00Z` | Same | No |
| `cancelled_at` | `null` | `NOW()` | **YES** |
| `shopify_subscription_id` | `35975627040` | Same | No |
| `shopify_recurring_charge_id` | `35975627040` | Same | No |
| `shopify_status` | `cancelled` | Same | No |
| `scheduled_plan_id` | `4961ace7-8048-49ee-96ef-5255e721e69c` | **???** | Need to verify |
| `scheduled_change_date` | `2026-05-21T10:00:00Z` | **???** | Need to verify |
| `pause_start` | `null` | Same | No |
| `pause_end` | `null` | Same | No |
| `pending_cancellation` | `false` | Same | No |
| `pending_cancellation_created_at` | `null` | Same | No |
| `pending_downgrade` | `false` | Same | No |
| `pending_downgrade_plan_id` | `4961ace7-8048-49ee-96ef-5255e721e69c` | **???** | Need to verify |
| `pending_downgrade_created_at` | `null` | Same | No |
| `original_subscription_started_at` | `2026-04-15T10:00:00Z` | Same | No |
| `created_at` | `2026-04-11T09:18:21Z` | Same | No |
| `updated_at` | `2026-04-21T03:06:22Z` | `NOW()` | **YES** |

### stores Table
| Column | Before | After | Changed |
|--------|--------|-------|---------|
| `paused` | `false` | `true` | **YES** |

---

## 4. Potential Issues to Verify

### Issue 1: Scheduled Fields Not Cleared
**Concern**: The code does NOT explicitly clear `scheduled_plan_id`, `scheduled_change_date`, or `pending_downgrade_plan_id` when a subscription is cancelled.

**Expected Behavior**: When a subscription is cancelled, all scheduled/pending fields should be cleared.

**Current Code Gap**: 
- In `SubscriptionSyncService._handle_status_transition()` (line 286-287), only `scheduled_plan_id` and `scheduled_change_date` are cleared
- `pending_downgrade_plan_id` is NOT cleared in the cancellation path

### Issue 2: pending_downgrade vs scheduled_plan_id Logic
**Concern**: The code distinguishes between `pending_downgrade` (awaiting approval) and scheduled downgrade (already approved), but the handling may be inconsistent.

**Current State**: 
- `pending_downgrade` = `false`
- But `pending_downgrade_plan_id` is still set
- `scheduled_plan_id` is also set

### Issue 3: Shopify Status Inconsistency
**Current State**: `shopify_status` is already `cancelled` but `status` is `active`
- This suggests a previous webhook may have failed or the sync is incomplete

---

## 5. Test Execution Plan

### Step 1: Trigger Cancellation
User triggers cancellation action in Shopify for subscription `35975627040`

### Step 2: Capture Webhook Payload
Expected webhook payload structure:
```json
{
  "app_subscription": {
    "id": "gid://shopify/AppSubscription/35975627040",
    "status": "CANCELLED",
    "name": "Yona Marketing - Growth",
    "updated_at": "2026-04-22TXX:XX:XXZ",
    "current_period_start": "2026-04-21T10:00:00Z",
    "current_period_end": "2026-05-21T10:00:00Z",
    "line_items": [...]
  }
}
```

### Step 3: Execute Verification Queries
After webhook processing, run:

```sql
-- Check subscription state
SELECT 
    id, status, cancelled_at, shopify_status,
    scheduled_plan_id, scheduled_change_date,
    pending_downgrade, pending_downgrade_plan_id,
    updated_at
FROM subscriptions 
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';

-- Check store state
SELECT id, paused, updated_at
FROM stores
WHERE id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

### Step 4: Compare Actual vs Expected

| Check | Expected | Actual | Pass/Fail |
|-------|----------|--------|-----------|
| subscription.status | `cancelled` | | |
| subscription.cancelled_at | NOT NULL | | |
| subscription.scheduled_plan_id | NULL (cleared) | | |
| subscription.scheduled_change_date | NULL (cleared) | | |
| subscription.pending_downgrade_plan_id | NULL (cleared) | | |
| stores.paused | `true` | | |

---

## 6. Expected vs Actual Comparison Template

### After Cancellation - Expected State

```sql
-- subscriptions table
{
  "id": "fd8efe0a-3564-4112-9f01-da7331c91aee",
  "status": "cancelled",
  "cancelled_at": "<timestamp>",
  "shopify_status": "cancelled",
  "scheduled_plan_id": null,
  "scheduled_change_date": null,
  "pending_downgrade": false,
  "pending_downgrade_plan_id": null,
  "updated_at": "<new_timestamp>"
}

-- stores table
{
  "id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
  "paused": true
}
```

### After Cancellation - Actual State (To Be Filled)

```sql
-- Run after webhook is received and processed
```

---

## 7. Gaps Identified in Code Review

### Gap 1: pending_downgrade_plan_id Not Cleared on Cancellation
**Location**: `subscription_sync_service.py` line 283-289
**Issue**: When status transitions to `cancelled`, only `scheduled_plan_id` and `scheduled_change_date` are cleared. `pending_downgrade_plan_id` remains set.

**Fix Recommendation**:
```python
# In _handle_status_transition() for cancelled case
elif new_status in ["cancelled", "expired"]:
    subscription.status = new_status
    subscription.cancelled_at = datetime.now(timezone.utc)
    subscription.scheduled_plan_id = None
    subscription.scheduled_change_date = None
    subscription.pending_downgrade_plan_id = None  # ADD THIS
    subscription.pending_downgrade = False  # ADD THIS
```

### Gap 2: Inconsistent Handling of pending_downgrade Fields
**Location**: `shopify_webhooks.py` lines 221-228
**Issue**: The pending downgrade handling only executes when `status == "active"`, but scheduled downgrades can also be cancelled.

---

## 8. Action Items

1. [ ] Trigger cancellation in Shopify
2. [ ] Capture webhook payload
3. [ ] Execute verification queries
4. [ ] Fill in "Actual State" section
5. [ ] Compare Expected vs Actual
6. [ ] Document any gaps found
7. [ ] Propose fixes if needed
