# Plan: Downgrade Subscription Inspection
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5

---

## 1. Current State Snapshot (BEFORE Downgrade)

### 1.1 Subscription Record
| Column | Value |
|--------|-------|
| subscription_id | fd8efe0a-3564-4112-9f01-da7331c91aee |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b |
| plan_name | Growth |
| plan_slug | growth |
| plan_price | $19.00 |
| status | active |
| shopify_status | ACTIVE |
| shopify_subscription_id | 35997057312 |
| shopify_recurring_charge_id | 35997057312 |
| current_period_start | 2026-04-25T10:24:28.000Z |
| current_period_end | 2026-05-25T10:24:28.000Z |
| cancelled_at | null |
| scheduled_plan_id | null |
| scheduled_change_date | null |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| pending_downgrade_created_at | null |
| pending_cancellation | false |
| pending_cancellation_created_at | null |
| pause_start | null |
| pause_end | null |
| billing_cycle | monthly |
| original_subscription_started_at | 2026-04-15T10:00:00.000Z |

### 1.2 Store Billing Summary (Latest Open)
| Column | Value |
|--------|-------|
| id | 546de6c1-93be-47f9-8856-535c07db1399 |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| billing_period_start | 2026-04-25T10:24:28.000Z |
| billing_period_end | 2026-05-25T10:24:28.000Z |
| total_recovered_revenue | 0.00 |
| free_tier_remaining | 0.00 |
| billable_revenue | 0.00 |
| calculated_fee | 0.00 |
| ai_messages_sent | 0 |
| ai_cost_incurred | 0.00 |
| emails_sent | 0 |
| status | open |

### 1.3 Plans
| Plan | ID | Price | Revenue Share | has_free_tier | free_tier_amount |
|------|-----|-------|---------------|---------------|------------------|
| Starter | 4961ace7-8048-49ee-96ef-5255e721e69c | $0.00 | 8% | true | $200.00 |
| Growth | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b | $19.00 | 5% | false | $0.00 |

---

## 2. Downgrade Flow Analysis

### 2.1 Entry Point
- **API Endpoint**: `POST /api/v1/billing/stores/{store_id}/downgrade`
- **File**: [billing.py:L794-L915](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L794-L915)
- **Service Method**: `BillingService.update_subscription_plan()`
- **File**: [billing_service.py:L214-L350](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/billing_service.py#L214-L350)

### 2.2 Phase 1: Initial Request (API Call)
**When merchant clicks "Downgrade to Starter"**

1. `BillingService.update_subscription_plan()` is called with:
   - `store_id = c0bd2655-f86e-4441-bf59-a7080e72f3e5`
   - `new_plan_id = 4961ace7-8048-49ee-96ef-5255e721e69c` (Starter)

2. **Database Reads**:
   - Query `subscriptions` where `store_id = ? AND status IN ['active', 'pending', 'pausing']`
   - Query `plans` for current plan (Growth)
   - Query `plans` for new plan (Starter)
   - Query `stores` for shop domain and access_token

3. **Downgrade Detection** (billing_service.py:L247-248):
   - `is_downgrade = new_plan.price_monthly < current_plan.price_monthly`
   - `$0.00 < $19.00` => `is_downgrade = true`

4. **Shopify API Call**:
   - Calls `ShopifyBillingService.update_app_subscription_plan()`
   - With `replacement_behavior = "APPLY_ON_NEXT_BILLING_CYCLE"`
   - This schedules the downgrade for next cycle (NOT immediate)

5. **Database Writes** (subscriptions table):
   | Column | Expected Change |
   |--------|-----------------|
   | pending_downgrade | false -> **true** |
   | pending_downgrade_plan_id | null -> **4961ace7-8048-49ee-96ef-5255e721e69c** |
   | pending_downgrade_created_at | null -> **NOW()** |
   | updated_at | updated to **NOW()** |

   - NOTE: `scheduled_plan_id` and `scheduled_change_date` are NOT set yet
   - They will be set when webhook/callback confirms approval

### 2.3 Phase 2: Merchant Approval in Shopify
**When merchant approves the downgrade in Shopify**

- Shopify redirects to callback URL: `/api/v1/billing/shopify-callback?shop={domain}&action=downgrade`
- **Handler**: [billing.py:L1135-L1578](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L1135-L1578)
- Specifically action == "downgrade" block: [billing.py:L1254-L1378](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L1254-L1378)

### 2.4 Phase 3: Callback Processing (action == "downgrade")
**In `shopify_billing_callback()` when action == "downgrade"**

1. **Find subscription**:
   - Query `subscriptions` where `store_id = ? AND status = 'active'`
   - Must have `pending_downgrade = true`

2. **Fetch new subscription details from Shopify GraphQL**:
   - Query Shopify for subscription details using charge_id
   - Extract: `currentPeriodEnd`, `name`, `status`, `createdAt`

3. **Build `new_shopify_data`** for sync service

4. **Call `SubscriptionSyncService.handle_plan_change()`**:
   - File: [subscription_sync_service.py:L505-L541](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/subscription_sync_service.py#L505-L541)
   - Parameters:
     - `subscription` (the local subscription object)
     - `new_plan_id = pending_downgrade_plan_id`
     - `new_shopify_data` (from Shopify API)
     - `is_downgrade = true`
     - `session` (DB session)

5. **Inside `handle_plan_change()` -> `_apply_plan_change_core()`**:
   - File: [subscription_sync_service.py:L704-L847](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/subscription_sync_service.py#L704-L847)

   a. **Detect downgrade timing** (`detect_downgrade_timing`):
      - Compare `old_period_end` vs `new_period_start`
      - If `new_start < old_end` -> "immediate"
      - If within 1 hour tolerance -> "next_cycle"
      - Otherwise -> "immediate" (default)

   b. **Apply plan change based on timing**:
      - If `timing == "immediate"`:
        - `subscription.plan_id = new_plan_id` (Starter)
        - `subscription.scheduled_plan_id = null`
        - `subscription.scheduled_change_date = null`
      - If `timing == "next_cycle"`:
        - `subscription.plan_id` stays as Growth
        - `subscription.scheduled_plan_id = new_plan_id` (Starter)
        - `subscription.scheduled_change_date = original_period_end`

   c. **Update period dates** from Shopify data

   d. **Update Shopify IDs** if changed

   e. **Clear pending downgrade flags**:
      - `subscription.pending_downgrade = false`
      - `subscription.pending_downgrade_plan_id = null`
      - `subscription.pending_downgrade_created_at = null`

   f. **Set status = "active"**, `cancelled_at = null`

   g. **Update `updated_at = NOW()`**

6. **After handle_plan_change returns**:
   - Clear pending downgrade flags AGAIN (redundant safety):
     - `subscription.pending_downgrade = false`
     - `subscription.pending_downgrade_created_at = null`
   - `subscription.updated_at = NOW()`
   - `session.commit()`

### 2.5 Phase 4: Billing Summary Reset
**If the downgrade is immediate**:

- `BillingCycleManager.reset_for_plan_switch()` may be called
- This archives old summary and creates new one with Starter plan's free tier ($200)

**If the downgrade is next_cycle**:

- No immediate billing reset
- Reset happens when the scheduled change date arrives

---

## 3. Expected Database Changes (AFTER Downgrade)

### 3.1 subscriptions table
| Column | Before | After (Immediate) | After (Next Cycle) |
|--------|--------|-------------------|-------------------|
| plan_id | cfdb0e30... (Growth) | 4961ace7... (Starter) | cfdb0e30... (Growth) |
| status | active | active | active |
| shopify_status | ACTIVE | ACTIVE | ACTIVE |
| scheduled_plan_id | null | null | 4961ace7... (Starter) |
| scheduled_change_date | null | null | 2026-05-25T10:24:28Z |
| pending_downgrade | false | false | false |
| pending_downgrade_plan_id | null | null | null |
| pending_downgrade_created_at | null | null | null |
| current_period_start | 2026-04-25T10:24:28Z | (from Shopify) | (from Shopify) |
| current_period_end | 2026-05-25T10:24:28Z | (from Shopify) | (from Shopify) |
| updated_at | 2026-04-25T10:24:29Z | NOW() | NOW() |

### 3.2 store_billing_summaries table (Immediate downgrade only)
| Column | Before | After |
|--------|--------|-------|
| status | open | closed (old) |
| free_tier_remaining | 0.00 | 200.00 (new summary) |
| billable_revenue | 0.00 | 0.00 |
| calculated_fee | 0.00 | 0.00 |

### 3.3 Key Invariants to Verify
1. [ ] `pending_downgrade` should be `false` after callback completes
2. [ ] If immediate: `plan_id` should be Starter plan ID
3. [ ] If next_cycle: `scheduled_plan_id` should be Starter plan ID, `plan_id` stays Growth
4. [ ] `status` should remain "active"
5. [ ] `cancelled_at` should be null
6. [ ] `updated_at` should be updated to recent timestamp
7. [ ] For immediate downgrade: new `store_billing_summaries` record should be created with `free_tier_remaining = 200.00`
8. [ ] For immediate downgrade: old billing summary should be archived (status = "closed")

---

## 4. Verification Queries (Run AFTER Downgrade)

### Query 1: Check subscription state
```sql
SELECT 
  id, plan_id, status, shopify_status,
  scheduled_plan_id, scheduled_change_date,
  pending_downgrade, pending_downgrade_plan_id,
  current_period_start, current_period_end,
  updated_at
FROM subscriptions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY updated_at DESC
LIMIT 1;
```

### Query 2: Check billing summaries
```sql
SELECT 
  id, billing_period_start, billing_period_end,
  free_tier_remaining, status, created_at, updated_at
FROM store_billing_summaries
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC
LIMIT 5;
```

### Query 3: Check plan details
```sql
SELECT 
  s.id, s.plan_id, p.name as plan_name, p.slug as plan_slug,
  p.price_monthly, p.has_free_tier, p.free_tier_amount
FROM subscriptions s
LEFT JOIN plans p ON s.plan_id = p.id
WHERE s.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY s.updated_at DESC
LIMIT 1;
```

---

## 5. Known Potential Issues / Edge Cases

1. **Timing Detection**: The `detect_downgrade_timing()` method compares `old_period_end` with `new_period_start`. In dev environments, Shopify may create the new subscription immediately, causing `new_start < old_end` and triggering "immediate" downgrade even when `APPLY_ON_NEXT_BILLING_CYCLE` was requested.

2. **Billing Summary Reset**: For next_cycle downgrades, the billing summary is NOT reset immediately. It should reset when the scheduled change takes effect. Need to verify this happens correctly.

3. **Free Tier**: Growth plan has `has_free_tier = false, free_tier_amount = 0`. Starter has `has_free_tier = true, free_tier_amount = 200`. After downgrade, the new billing summary should reflect Starter's free tier.

4. **Pending Flags**: The pending_downgrade flags are cleared in TWO places:
   - Inside `_apply_plan_change_core()` (subscription_sync_service.py:L811-L831)
   - In the callback handler after `handle_plan_change()` returns (billing.py:L1360-L1362)
   This is redundant but should be safe.

5. **Shopify Webhook Race Condition**: A webhook may also trigger `sync_from_shopify()` which could process the plan change. Need to verify idempotency.

---

## 6. Execution Checklist

- [ ] User triggers downgrade action in UI
- [ ] Wait for callback/webhook to complete
- [ ] Run Verification Query 1 (subscription state)
- [ ] Run Verification Query 2 (billing summaries)
- [ ] Run Verification Query 3 (plan details)
- [ ] Compare actual results with Expected Changes table
- [ ] Document any discrepancies
