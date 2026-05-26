# Shopify Status Inconsistency Analysis Plan

## 1. Current State Summary

### Database State (Store: c0bd2655-f86e-4441-bf59-a7080e72f3e5)

| Field | Value | Notes |
|-------|-------|-------|
| `subscription.status` | `active` | Local status |
| `subscription.shopify_status` | `cancelled` | ⚠️ **INCONSISTENT** |
| `subscription.cancelled_at` | `null` | Not set despite shopify_status=cancelled |
| `subscription.shopify_subscription_id` | `35975627040` | Valid Shopify subscription ID |
| `subscription.updated_at` | `2026-04-21T03:06:22Z` | Last update time |

### Key Finding
**`shopify_status` is already `cancelled` but `status` is still `active`** - This indicates a previous sync issue or partial update.

---

## 2. Root Cause Analysis

### 2.1 Code Review: Where is `shopify_status` Updated?

After searching the entire codebase, I found that **`shopify_status` is NEVER updated in the main sync flow**:

| File | Line | Context |
|------|------|---------|
| `billing.py` | 62 | Column definition only |
| `subscription_sync_service.py` | - | **NO update to shopify_status** |
| `shopify_webhooks.py` | - | **NO update to shopify_status** |

**Critical Discovery**: The `sync_from_shopify()` method updates `subscription.status` but does NOT update `subscription.shopify_status`!

### 2.2 The Sync Flow Gap

```python
# In subscription_sync_service.py - sync_from_shopify()
# Line 72-73:
old_status = subscription.status  # This is local 'status' column
new_status = shopify_data.get('status', '').lower()  # This is from Shopify

# Line 83-87:
if old_status != new_status:
    changes_made = SubscriptionSyncService._handle_status_transition(
        subscription, old_status, new_status, shopify_data
    )
```

**Problem**: The code compares local `status` with Shopify's status and updates local `status`, but **`shopify_status` column is never set**!

### 2.3 Where shopify_status IS Updated (Scripts Only)

The `shopify_status` column is only updated in maintenance scripts:

1. **`fix_paused_subscriptions_shopify_sync.py`** (line 188, 205)
   - Updates `shopify_status` when fixing paused subscriptions
   - Only runs manually, not in normal flow

2. **`query_shopify_subscription_status.py`** (line 232)
   - Read-only query, not an update

### 2.4 How shopify_status Became "cancelled"

Given the current state, there are two possibilities:

#### Scenario A: Manual Script Execution
Someone ran a script that updated `shopify_status` to "cancelled" without updating `status`.

#### Scenario B: Partial Webhook Processing
A webhook was received but the sync was interrupted or failed after setting `shopify_status` but before setting `status`.

#### Scenario C: Direct Database Update
A migration or manual SQL update set `shopify_status` directly.

---

## 3. Verification Steps

### Step 1: Query Shopify API Directly
Run the verification script to get the REAL Shopify status:

```bash
cd e:\workspaces\ai_revenue_agent\yona-marketing\backend
python scripts\query_shopify_subscription_status.py
```

**Expected Output**:
- If Shopify returns `CANCELLED`: Then our `shopify_status` is correct, but `status` is wrong
- If Shopify returns `ACTIVE`: Then both our statuses are wrong

### Step 2: Check Webhook Logs
Look for recent webhook processing logs for subscription `35975627040`:

```sql
-- Check if there are any billing events related to this subscription
SELECT * FROM billing_events 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid
ORDER BY created_at DESC
LIMIT 10;
```

### Step 3: Check Application Logs
Search logs for:
- `[SYNC]` messages for subscription `fd8efe0a-3564-4112-9f01-da7331c91aee`
- `[WEBHOOK]` messages for Shopify subscription `35975627040`
- Any errors during sync

---

## 4. Expected vs Actual Code Behavior

### Expected Behavior
When a webhook is received with `status: "cancelled"`:

1. `sync_from_shopify()` is called
2. `subscription.status` should be updated to `"cancelled"`
3. `subscription.shopify_status` should be updated to `"cancelled"`
4. `subscription.cancelled_at` should be set to current timestamp
5. `store.paused` should be set to `true`

### Actual Code Behavior (BUG FOUND)

In `subscription_sync_service.py`:

```python
# Line 283-289: Cancellation handling
elif new_status in ["cancelled", "expired"]:
    subscription.status = new_status                    # ✓ Updated
    subscription.cancelled_at = datetime.now(timezone.utc)  # ✓ Updated
    subscription.scheduled_plan_id = None               # ✓ Cleared
    subscription.scheduled_change_date = None           # ✓ Cleared
    # MISSING: subscription.shopify_status = new_status  # ✗ NOT UPDATED!
```

**The `shopify_status` field is never updated in the sync flow!**

---

## 5. Fix Required

### Fix 1: Update shopify_status in sync_from_shopify()

```python
# In subscription_sync_service.py, after line 87:
if old_status != new_status:
    logger.info(f"[SYNC] Status transition: {old_status} -> {new_status}")
    changes_made = SubscriptionSyncService._handle_status_transition(
        subscription, old_status, new_status, shopify_data
    )
    # ADD THIS LINE:
    subscription.shopify_status = new_status
```

### Fix 2: Update shopify_status in _handle_status_transition()

```python
# At the end of _handle_status_transition() method:
# Add before each return statement:
subscription.shopify_status = new_status
```

---

## 6. Immediate Action Plan

### Step 1: Verify Shopify's Actual Status
```bash
python scripts/query_shopify_subscription_status.py
```

### Step 2: If Shopify Shows CANCELLED
Run the fix script to sync the statuses:

```sql
-- Manual fix SQL
UPDATE subscriptions 
SET 
    status = 'cancelled',
    cancelled_at = NOW(),
    shopify_status = 'cancelled',
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';

UPDATE stores
SET paused = true
WHERE id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

### Step 3: Apply Code Fix
Add `shopify_status` update to the sync flow in `subscription_sync_service.py`.

### Step 4: Test
1. Trigger a test webhook
2. Verify both `status` and `shopify_status` are updated correctly

---

## 7. Summary of Findings

| Issue | Severity | Location |
|-------|----------|----------|
| `shopify_status` never updated in sync flow | **HIGH** | `subscription_sync_service.py` |
| `status` and `shopify_status` are inconsistent | **HIGH** | Database state |
| `cancelled_at` is null despite cancelled status | **MEDIUM** | Database state |

### Root Cause
The `shopify_status` column was added to track Shopify's reported status separately from our local `status`, but the code to update it was never implemented in the main sync flow. It is only updated in manual fix scripts.

### Impact
- Data inconsistency between local state and Shopify
- Difficult to debug subscription issues
- Scheduled downgrades may not work correctly
