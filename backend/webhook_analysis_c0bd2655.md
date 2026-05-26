# Webhook Payload Analysis Report
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
## Analysis Time: 2026-04-22 18:42:53

---

## 1. WEBHOOK EVENTS RECEIVED

### Event 1: Legacy Subscription Cancelled
```json
{
  "app_subscription": {
    "admin_graphql_api_id": "gid://shopify/AppSubscription/35980935456",
    "name": "Growth",
    "status": "CANCELLED",
    "admin_graphql_api_shop_id": "gid://shopify/Shop/99472933152",
    "created_at": "2026-04-22T05:44:25-04:00",
    "updated_at": "2026-04-22T06:42:51-04:00",
    "currency": "USD",
    "capped_amount": "500.0",
    "price": "19.00",
    "interval": "every_30_days",
    "plan_handle": null
  }
}
```

### Event 2: New Subscription Active
```json
{
  "app_subscription": {
    "admin_graphql_api_id": "gid://shopify/AppSubscription/35981164832",
    "name": "Starter",
    "status": "ACTIVE",
    "admin_graphql_api_shop_id": "gid://shopify/Shop/99472933152",
    "created_at": "2026-04-22T06:42:37-04:00",
    "updated_at": "2026-04-22T06:42:52-04:00",
    "currency": "USD",
    "capped_amount": "500.0",
    "price": "0.00",
    "interval": "every_30_days",
    "plan_handle": null
  }
}
```

---

## 2. PAYLOAD STRUCTURE ANALYSIS

### Key Observations:

| Field | Event 1 (Legacy) | Event 2 (New) | Notes |
|-------|------------------|---------------|-------|
| `admin_graphql_api_id` | gid://shopify/AppSubscription/35980935456 | gid://shopify/AppSubscription/35981164832 | Different IDs |
| `name` | "Growth" | "Starter" | Plan names without "Yona Marketing - " prefix |
| `status` | "CANCELLED" | "ACTIVE" | State transition |
| `price` | "19.00" | "0.00" | Price change reflects plan change |
| `created_at` | 05:44:25 | 06:42:37 | ~1 hour apart (dev env immediate switch) |
| `plan_handle` | null | null | Not used |

### Critical Issue: Missing Fields

The webhook payload is **MISSING** these critical fields that the code expects:

1. **`current_period_start`** - Not present in payload
2. **`current_period_end`** - Not present in payload
3. **`id`** - The code expects this, but payload has `admin_graphql_api_id`

---

## 3. PLAN DETECTION ANALYSIS

### How Plan Detection Works (detect_plan_from_name):

```python
# From subscription_management_service.py:L348-377
if "-" in subscription_name:
    parts = subscription_name.rsplit("-", 1)
    plan_identifier = parts[1].strip()
else:
    plan_identifier = subscription_name.strip()

# Query for matching plan (case-insensitive)
plan = session.query(Plan).filter(
    Plan.is_active == True
).filter(
    Plan.name.ilike(f"%{plan_identifier}%")
).first()
```

### Plan Detection for "Starter":

**Query Used:**
```sql
SELECT * FROM plans 
WHERE is_active = true 
AND name ILIKE '%Starter%';
```

**Results:** Returns 67 plans! Including:
- `4961ace7-8048-49ee-96ef-5255e721e69c` - "Starter" (the correct one)
- `44ca9327-03d7-433b-ae91-9bcb8813663e` - "Starter Test" 
- And 65 more "Starter Test" plans...

**Problem:** The query uses `.first()` which returns the **first match** - this is non-deterministic!

### Plan Detection for "Growth":

**Query Used:**
```sql
SELECT * FROM plans 
WHERE is_active = true 
AND name ILIKE '%Growth%';
```

**Results:** Returns 67 plans! Including:
- `cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b` - "Growth" (the correct one)
- `2bc2d6b9-cee8-4612-9c05-e928793e1e17` - "Growth Test" (what we got!)
- And 65 more "Growth Test" plans...

---

## 4. ROOT CAUSE OF BUGS

### Bug 1: Wrong Plan Selected (Growth Test instead of Growth)

**Why it happened:**
1. Webhook received with `name: "Growth"`
2. `detect_plan_from_name()` queried: `name ILIKE '%Growth%'`
3. Database returned 67 matching plans
4. `.first()` returned "Growth Test" (ID: 2bc2d6b9-cee8-4612-9c05-e928793e1e17)
5. Subscription was updated with wrong plan_id

**Expected:** `cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b` (Growth, $19/month)
**Actual:** `2bc2d6b9-cee8-4612-9c05-e928793e1e17` (Growth Test, $39/month)

### Bug 2: Empty shopify_subscription_id

**Why it happened:**
1. Code looks for `new_shopify_data.get("id", "")` (line 161)
2. Webhook payload has `admin_graphql_api_id`, not `id`
3. Empty string was stored

**Code:**
```python
shopify_subscription_id = new_shopify_data.get("id", "")
# Result: "" (empty string)
```

**Expected:** "35981164832" (from admin_graphql_api_id)
**Actual:** "" (empty)

### Bug 3: Missing Period Dates

**Why it happened:**
1. Webhook payload doesn't include `current_period_start` or `current_period_end`
2. Code falls back to calculating dates (lines 132-158)
3. This may cause billing period misalignment

---

## 5. WEBHOOK PROCESSING FLOW ANALYSIS

### Step-by-Step What Happened:

1. **18:42:53,431** - Webhook 1 received (Growth CANCELLED)
   - Status: CANCELLED
   - Subscription found by ID: 35980935456
   - No plan change handling triggered (status is not "active")

2. **18:42:53,903** - Error log: "Subscription not found for Shopify ID:"
   - This was for the NEW subscription (35981164832)
   - Lookup by shopify_subscription_id failed (expected - it's new)

3. **18:42:53,937** - Webhook 2 received (Starter ACTIVE)
   - Status: ACTIVE
   - Subscription NOT found by ID: 35981164832 (new ID)
   - Fallback triggered: `handle_plan_change()` called
   - Plan detection: "Starter" → returned first match (correct: 4961ace7...)
   - **BUT** the code then continued processing...

Wait - there's confusion here. Let me check the current state again.

---

## 6. CURRENT STATE VERIFICATION

### Current Subscription State:
```sql
SELECT plan_id, shopify_subscription_id, scheduled_plan_id 
FROM subscriptions 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

**Result:**
- plan_id: `2bc2d6b9-cee8-4612-9c05-e928793e1e17` (Growth Test - WRONG!)
- shopify_subscription_id: "" (EMPTY - WRONG!)
- scheduled_plan_id: `4961ace7-8048-49ee-96ef-5255e721e69c` (Starter - correct)

### Analysis:

The subscription is in a **broken state**:
1. It's on "Growth Test" plan ($39) instead of "Growth" ($19) or "Starter" ($0)
2. Shopify subscription ID is empty
3. scheduled_plan_id is set to Starter (correct for scheduled downgrade)

---

## 7. IMPLEMENTATION ISSUES

### Issue 1: Plan Detection Query is Too Broad

**Current:**
```python
Plan.name.ilike(f"%{plan_identifier}%")
```

This matches ANY plan containing the identifier as a substring.

**Problem:**
- "Growth" matches "Growth Test", "Test Growth", etc.
- "Starter" matches "Starter Test", etc.

**Fix Needed:**
```python
# Option 1: Exact match
Plan.name.ilike(plan_identifier)

# Option 2: Match with proper prefix handling
Plan.name.ilike(f"%{plan_identifier}")  # Ends with plan name
```

### Issue 2: Webhook Payload Field Mapping

**Current Code Expects:**
- `id` → Shopify subscription ID
- `current_period_start` → Period start
- `current_period_end` → Period end

**Actual Webhook Provides:**
- `admin_graphql_api_id` → Full GID
- No period dates!

**Fix Needed:**
```python
# Extract ID from admin_graphql_api_id
shopify_subscription_id = new_shopify_data.get("admin_graphql_api_id", "").replace("gid://shopify/AppSubscription/", "")

# Handle missing period dates with proper fallbacks
```

### Issue 3: No Validation on shopify_subscription_id

**Current:**
```python
predecessor.shopify_subscription_id = shopify_subscription_id
```

No check if shopify_subscription_id is empty!

**Fix Needed:**
```python
if shopify_subscription_id:
    predecessor.shopify_subscription_id = shopify_subscription_id
else:
    logger.warning("Empty shopify_subscription_id, not updating")
```

---

## 8. CORRECT BEHAVIOR FOR DEV ENVIRONMENT

In development environment, Shopify processes scheduled downgrades immediately. The expected behavior should be:

1. **Old subscription (Growth)** receives CANCELLED webhook
   - Should mark as cancelled or ignore (since new one is active)

2. **New subscription (Starter)** receives ACTIVE webhook
   - Should update existing subscription record:
     - `plan_id` → Starter (immediate change in dev)
     - `shopify_subscription_id` → 35981164832
     - `scheduled_plan_id` → null (already applied)
     - `scheduled_change_date` → null (already applied)
     - `status` → active

---

## 9. SUMMARY OF GAPS

| Issue | Severity | Root Cause |
|-------|----------|------------|
| Wrong plan (Growth Test) | 🔴 Critical | Plan detection query too broad |
| Empty shopify_subscription_id | 🔴 Critical | Wrong field name in payload |
| Missing period dates | 🟡 Medium | Not provided in webhook payload |
| pending_downgrade_plan_id not cleared | 🟡 Medium | Incomplete state cleanup |

---

## 10. RECOMMENDED FIXES

### Immediate Data Fix:
```sql
-- Fix the subscription state
UPDATE subscriptions
SET 
    plan_id = '4961ace7-8048-49ee-96ef-5255e721e69c',  -- Starter plan (dev env immediate)
    shopify_subscription_id = '35981164832',  -- New Shopify ID from webhook
    scheduled_plan_id = NULL,  -- Already applied in dev
    scheduled_change_date = NULL,  -- Already applied in dev
    pending_downgrade_plan_id = NULL,
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
```

### Code Fixes Required:

1. **Fix plan detection** in `subscription_management_service.py:L373-377`
2. **Fix field mapping** in `shopify_webhooks.py:L139` to use `admin_graphql_api_id`
3. **Add validation** to prevent empty shopify_subscription_id
4. **Handle missing period dates** gracefully

---

## 11. VERIFICATION CHECKLIST

After fixes are applied:
- [ ] Plan is "Starter" (4961ace7-8048-49ee-96ef-5255e721e69c)
- [ ] shopify_subscription_id is "35981164832"
- [ ] scheduled_plan_id is NULL
- [ ] scheduled_change_date is NULL
- [ ] status is "active"
- [ ] pending_downgrade fields are cleared
