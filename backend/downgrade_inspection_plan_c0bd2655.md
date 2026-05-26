# Downgrade Inspection Plan
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5

---

## 1. Current State Snapshot (BEFORE Downgrade)

### 1.1 Subscription Information
| Field | Value |
|-------|-------|
| subscription_id | fd8efe0a-3564-4112-9f01-da7331c91aee |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b |
| plan_name | Growth |
| plan_slug | growth |
| shopify_subscription_id | 35980935456 |
| status | active |
| current_period_start | 2026-04-22T09:44:56.000Z |
| current_period_end | 2026-05-22T09:44:56.000Z |
| scheduled_plan_id | null |
| scheduled_change_date | null |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| pending_downgrade_created_at | null |
| created_at | 2026-04-11T09:18:21.944Z |
| updated_at | 2026-04-22T10:13:58.583Z |

### 1.2 Plan Details (Reference)
**Current Plan (Growth):**
- id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b
- price_monthly: $19.00
- revenue_share_percentage: 5%
- has_free_tier: false
- free_tier_amount: $0.00

**Target Plan (Starter):**
- id: 4961ace7-8048-49ee-96ef-5255e721e69c
- price_monthly: $0.00
- revenue_share_percentage: 8%
- has_free_tier: true
- free_tier_amount: $200.00

---

## 2. Downgrade Flow Analysis

### 2.1 Flow Overview
The downgrade process involves 3 main phases:
1. **Phase 1: Initial Downgrade Request** (API: `POST /stores/{store_id}/downgrade`)
2. **Phase 2: Merchant Approval in Shopify** (User action in Shopify admin)
3. **Phase 3: Callback Processing** (API: `GET /billing/shopify-callback?action=downgrade`)

### 2.2 Phase 1: Initial Downgrade Request
**File:** `billing.py:L789-L899`
**Service:** `billing_service.py:L211-L347`

**Database Operations (Column Level):**

| Table | Column | Operation | Value | Description |
|-------|--------|-----------|-------|-------------|
| subscriptions | pending_downgrade | UPDATE | true | Marks downgrade as pending approval |
| subscriptions | pending_downgrade_plan_id | UPDATE | 4961ace7-8048-49ee-96ef-5255e721e69c | Stores target plan ID (Starter) |
| subscriptions | pending_downgrade_created_at | UPDATE | NOW() | Timestamp of downgrade request |
| subscriptions | updated_at | UPDATE | NOW() | General update timestamp |

**Expected State After Phase 1:**
- pending_downgrade: true
- pending_downgrade_plan_id: 4961ace7-8048-49ee-96ef-5255e721e69c
- pending_downgrade_created_at: [current timestamp]
- plan_id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (unchanged - still Growth)
- scheduled_plan_id: null (NOT set yet - will be set in Phase 3)
- scheduled_change_date: null (NOT set yet - will be set in Phase 3)

### 2.3 Phase 2: Merchant Approval in Shopify
- Merchant clicks approval button in Shopify admin
- Shopify redirects to callback URL with `action=downgrade` parameter
- No database operations in this phase

### 2.4 Phase 3: Callback Processing
**File:** `billing.py:L1248-L1373`
**Service:** `subscription_sync_service.py:L404-L467`

**Database Operations (Column Level):**

| Table | Column | Operation | Value | Description |
|-------|--------|-----------|-------|-------------|
| subscriptions | scheduled_plan_id | UPDATE | 4961ace7-8048-49ee-96ef-5255e721e69c | Sets scheduled plan to Starter |
| subscriptions | scheduled_change_date | UPDATE | 2026-05-22T09:44:56.000Z | Sets change date to current_period_end |
| subscriptions | pending_downgrade | UPDATE | false | Clears pending flag |
| subscriptions | pending_downgrade_plan_id | UPDATE | null | Clears pending plan ID |
| subscriptions | pending_downgrade_created_at | UPDATE | null | Clears pending timestamp |
| subscriptions | updated_at | UPDATE | NOW() | General update timestamp |

**Expected State After Phase 3:**
- pending_downgrade: false
- pending_downgrade_plan_id: null
- pending_downgrade_created_at: null
- plan_id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (unchanged - still Growth until next cycle)
- scheduled_plan_id: 4961ace7-8048-49ee-96ef-5255e721e69c (Starter plan)
- scheduled_change_date: 2026-05-22T09:44:56.000Z (current_period_end)

---

## 3. Execution Checklist

After you trigger the downgrade action, I will execute the following verification steps:

### Step 1: Verify Phase 1 (After Initial API Call)
```sql
SELECT 
    pending_downgrade,
    pending_downgrade_plan_id,
    pending_downgrade_created_at,
    plan_id,
    scheduled_plan_id,
    scheduled_change_date,
    updated_at
FROM subscriptions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND status = 'active'
ORDER BY created_at DESC
LIMIT 1;
```

**Expected Result:**
- pending_downgrade: true
- pending_downgrade_plan_id: 4961ace7-8048-49ee-96ef-5255e721e69c
- pending_downgrade_created_at: [recent timestamp]
- plan_id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b
- scheduled_plan_id: null
- scheduled_change_date: null

### Step 2: Verify Phase 3 (After Merchant Approval)
```sql
SELECT 
    pending_downgrade,
    pending_downgrade_plan_id,
    pending_downgrade_created_at,
    plan_id,
    scheduled_plan_id,
    scheduled_change_date,
    updated_at
FROM subscriptions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND status = 'active'
ORDER BY created_at DESC
LIMIT 1;
```

**Expected Result:**
- pending_downgrade: false
- pending_downgrade_plan_id: null
- pending_downgrade_created_at: null
- plan_id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b
- scheduled_plan_id: 4961ace7-8048-49ee-96ef-5255e721e69c
- scheduled_change_date: 2026-05-22T09:44:56.000Z

---

## 4. Gap Analysis Framework

After execution, I will compare actual vs expected states:

| Check Point | Expected | Actual | Status |
|-------------|----------|--------|--------|
| Phase 1 - pending_downgrade | true | | |
| Phase 1 - pending_downgrade_plan_id | Starter UUID | | |
| Phase 1 - plan_id unchanged | Growth UUID | | |
| Phase 1 - scheduled_plan_id | null | | |
| Phase 3 - pending_downgrade | false | | |
| Phase 3 - pending_downgrade_plan_id | null | | |
| Phase 3 - scheduled_plan_id | Starter UUID | | |
| Phase 3 - scheduled_change_date | 2026-05-22T09:44:56.000Z | | |
| Phase 3 - plan_id unchanged | Growth UUID | | |

---

## 5. Key Code References

1. **Downgrade Endpoint:** `billing.py:L789-L899`
2. **Update Subscription Plan Service:** `billing_service.py:L211-L347`
3. **Callback Handler:** `billing.py:L1248-L1373`
4. **Plan Change Handler:** `subscription_sync_service.py:L404-L467`
5. **Downgrade Timing Detection:** `subscription_sync_service.py:L470-L506`
6. **Subscription Model:** `billing.py:L46-L85`

---

## 6. Notes

1. **Timing Logic:** The downgrade uses `APPLY_ON_NEXT_BILLING_CYCLE` replacement behavior in Shopify, which means the actual plan change happens at the next billing cycle (2026-05-22).

2. **Free Tier:** The free tier adjustment from $0 (Growth) to $200 (Starter) will be handled by the monthly billing reset service when the downgrade takes effect, not immediately.

3. **Plan ID Persistence:** The `plan_id` column should remain as Growth (cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b) throughout the entire process until the next billing cycle actually occurs.

4. **Pending vs Scheduled:** There's a clear distinction:
   - `pending_*` fields = Waiting for merchant approval in Shopify
   - `scheduled_*` fields = Approved and scheduled for next billing cycle
