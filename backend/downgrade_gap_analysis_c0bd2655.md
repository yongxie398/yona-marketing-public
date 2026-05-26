# Downgrade Gap Analysis Report
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
## Analysis Time: 2026-04-22 18:45:05

---

## 1. ACTUAL STATE (After Downgrade)

| Field | Actual Value | Status |
|-------|--------------|--------|
| id | fd8efe0a-3564-4112-9f01-da7331c91aee | ✅ Same |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 | ✅ Same |
| **plan_id** | **2bc2d6b9-cee8-4612-9c05-e928793e1e17** | ⚠️ **CHANGED** |
| **shopify_subscription_id** | **"" (EMPTY)** | ❌ **BROKEN** |
| status | active | ✅ Same |
| pending_downgrade | false | ✅ Expected |
| **pending_downgrade_plan_id** | **4961ace7-8048-49ee-96ef-5255e721e69c** | ❌ **NOT CLEARED** |
| scheduled_plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c | ✅ Expected |
| scheduled_change_date | 2026-05-22T10:42:54.049Z | ✅ Expected |
| current_period_start | 2026-04-22T10:45:05.645Z | ✅ Updated |
| current_period_end | 2026-05-22T10:45:05.645Z | ✅ Updated |
| updated_at | 2026-04-22T10:45:05.687Z | ✅ Updated |

---

## 2. EXPECTED VS ACTUAL COMPARISON

### Expected State (Per Plan)
| Field | Expected | Actual | Gap |
|-------|----------|--------|-----|
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (Growth) | 2bc2d6b9-cee8-4612-9c05-e928793e1e17 | ❌ **WRONG PLAN** |
| shopify_subscription_id | 35980935456 | "" (EMPTY) | ❌ **LOST** |
| pending_downgrade | false | false | ✅ OK |
| pending_downgrade_plan_id | null | 4961ace7-8048-49ee-96ef-5255e721e69c | ❌ **NOT CLEARED** |
| pending_downgrade_created_at | null | ? | ❓ Need to check |
| scheduled_plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c (Starter) | 4961ace7-8048-49ee-96ef-5255e721e69c | ✅ OK |
| scheduled_change_date | 2026-05-22T09:44:56.000Z | 2026-05-22T10:42:54.049Z | ⚠️ Close enough |

---

## 3. CRITICAL GAPS IDENTIFIED

### 🔴 GAP 1: plan_id Changed to Wrong Plan
**Expected:** plan_id should remain as Growth (cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b) until next billing cycle

**Actual:** plan_id changed to 2bc2d6b9-cee8-4612-9c05-e928793e1e17

**Problem:** Looking up this plan ID:
```sql
SELECT * FROM plans WHERE id = '2bc2d6b9-cee8-4612-9c05-e928793e1e17';
```
This is "Growth Test" plan (price $39), NOT the Starter plan!

**Impact:** 
- Store is now on wrong plan
- Revenue share calculation will be incorrect
- Free tier settings are wrong

---

### 🔴 GAP 2: shopify_subscription_id is EMPTY
**Expected:** Should contain the Shopify subscription ID (35980935456 or new one)

**Actual:** Empty string ""

**Impact:**
- Webhook processing will fail (as we saw)
- Future billing operations may fail
- Cannot sync with Shopify

---

### 🔴 GAP 3: pending_downgrade_plan_id NOT CLEARED
**Expected:** Should be null after callback processing

**Actual:** Still contains Starter plan ID (4961ace7-8048-49ee-96ef-5255e721e69c)

**Impact:**
- Inconsistent state
- May cause issues with future plan changes

---

### 🔴 GAP 4: Callback Went to Wrong Endpoint
**Expected:** Callback should go to `/api/v1/billing/shopify-callback?action=downgrade`

**Actual:** Callback went to `/api/auth/callback` with `message: 'downgrade_scheduled'`

**Root Cause:** The return_url in the downgrade flow may be misconfigured, or Shopify redirected to auth callback instead of billing callback.

---

## 4. ROOT CAUSE ANALYSIS

### What Happened:

1. **Initial Downgrade Request** (Phase 1)
   - ✅ `pending_downgrade` was set to true
   - ✅ `pending_downgrade_plan_id` was set to Starter
   - ✅ Shopify API called with `APPLY_ON_NEXT_BILLING_CYCLE`

2. **Merchant Approval in Shopify**
   - ✅ Merchant approved the downgrade
   - ❌ Shopify redirected to `/api/auth/callback` instead of billing callback
   - This suggests the `return_url` parameter was not properly passed to Shopify

3. **Webhook Processing** (Instead of Callback)
   - A webhook was received with new subscription data
   - The webhook handler in `shopify_webhooks.py` processed it
   - `SubscriptionManagementService.handle_plan_change()` was called
   - This method **immediately updates plan_id** (wrong for scheduled downgrades!)

### The Bug:

In `subscription_management_service.py:L167-L175`:
```python
# Update the existing subscription
predecessor.plan_id = plan_id  # ❌ IMMEDIATE UPDATE - WRONG FOR SCHEDULED DOWNGRADES!
predecessor.shopify_subscription_id = shopify_subscription_id
predecessor.shopify_recurring_charge_id = shopify_subscription_id
predecessor.status = "active"
predecessor.cancelled_at = None
predecessor.current_period_start = current_period_start
predecessor.current_period_end = current_period_end
predecessor.updated_at = datetime.now(timezone.utc)
```

This code **immediately updates plan_id**, but for scheduled downgrades, the plan_id should NOT change until the next billing cycle!

Also, the `shopify_subscription_id` is being set to empty string because the webhook payload may have had an empty ID.

---

## 5. CORRECT BEHAVIOR (Per Original Plan)

For scheduled downgrades, the expected flow was:

1. **Phase 1:** Set `pending_downgrade=true`, `pending_downgrade_plan_id=Starter`
2. **Phase 3 (Callback):** 
   - Set `scheduled_plan_id=Starter`
   - Set `scheduled_change_date=current_period_end`
   - Clear `pending_*` fields
   - **DO NOT CHANGE plan_id** (keep as Growth)
   - **DO NOT CHANGE shopify_subscription_id**

---

## 6. RECOMMENDED FIXES

### Immediate Fix (Data Correction):
```sql
-- Fix the subscription state
UPDATE subscriptions
SET 
    plan_id = 'cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b',  -- Growth plan
    shopify_subscription_id = '35980935456',  -- Original Shopify ID
    pending_downgrade_plan_id = NULL,
    pending_downgrade_created_at = NULL,
    updated_at = NOW()
WHERE id = 'fd8efe0a-3564-4112-9f01-da7331c91aee';
```

### Code Fix (Prevent Future Issues):

1. **Fix the return_url** in `billing_service.py:L299` to ensure Shopify redirects to the correct callback
2. **Fix `handle_plan_change`** in `subscription_management_service.py` to check for scheduled downgrades and NOT update plan_id immediately
3. **Add validation** to ensure `shopify_subscription_id` is not set to empty string

---

## 7. SUMMARY

| Issue | Severity | Status |
|-------|----------|--------|
| plan_id changed to wrong plan | 🔴 Critical | Needs fix |
| shopify_subscription_id empty | 🔴 Critical | Needs fix |
| pending_downgrade_plan_id not cleared | 🟡 Medium | Needs fix |
| Callback went to wrong endpoint | 🟡 Medium | Needs investigation |
| scheduled_plan_id correct | ✅ OK | - |
| scheduled_change_date correct | ✅ OK | - |

**The downgrade flow is BROKEN.** The store is now in an inconsistent state with:
- Wrong plan (Growth Test instead of Growth)
- Empty Shopify subscription ID
- Uncleared pending downgrade fields
