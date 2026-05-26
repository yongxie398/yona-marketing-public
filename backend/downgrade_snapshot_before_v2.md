# Downgrade Snapshot - BEFORE Action (v2)
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
## Timestamp: 2026-04-22 (Current State After Fix)

---

## Current Subscription State

| Field | Value |
|-------|-------|
| subscription_id | fd8efe0a-3564-4112-9f01-da7331c91aee |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c |
| plan_name | Starter |
| plan_slug | starter |
| plan_price | $0.00 |
| shopify_subscription_id | 35982737696 |
| status | active |
| current_period_start | 2026-04-22T15:53:10.000Z |
| current_period_end | 2026-05-22T15:53:10.000Z |
| scheduled_plan_id | null |
| scheduled_plan_name | null |
| scheduled_change_date | null |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| pending_downgrade_plan_name | null |
| pending_downgrade_created_at | null |
| created_at | 2026-04-11T09:18:21.944Z |
| updated_at | 2026-04-22T07:54:11.379Z |

---

## Important Note

The store is currently on the **Starter** plan. This appears to be from the previous downgrade test. To properly test the new fix, we need to:

1. First upgrade back to Growth plan (to reset the state)
2. Then trigger a new downgrade
3. Verify that the "Scheduled Downgrade" banner does NOT appear

## Expected Behavior After New Downgrade (with Fix)

### Phase 1: After Initial API Call
| Field | Expected Value |
|-------|----------------|
| plan_id | Growth (current plan) |
| shopify_subscription_id | Current ID |
| pending_downgrade | true |
| pending_downgrade_plan_id | Starter |
| scheduled_plan_id | null |
| scheduled_change_date | null |

### Phase 2: After Merchant Approval (Immediate Downgrade in Dev)
| Field | Expected Value |
|-------|----------------|
| plan_id | Starter (changed immediately) |
| shopify_subscription_id | New ID from webhook |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| scheduled_plan_id | null (KEY FIX - should be null for immediate) |
| scheduled_change_date | null (KEY FIX - should be null for immediate) |

### UI Expected Result
- Current Plan: Starter ✅
- **NO "Scheduled Downgrade" banner** (because scheduled_plan_id is null) ✅

---

## Plan Details for Reference

**Current Plan (Starter):**
- id: 4961ace7-8048-49ee-96ef-5255e721e69c
- price: $0.00/month
- revenue_share: 8%
- free_tier: $200

**Target Plan for Test (Growth):**
- id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b
- price: $19.00/month
- revenue_share: 5%

---

## Ready for Test

**Current State:** Already on Starter plan from previous test.

To properly test the fix:
1. Upgrade back to Growth plan first
2. Then trigger downgrade to Starter
3. Verify no "Scheduled Downgrade" banner appears

**OR** if you want to test from current state:
- The current state already shows the fix is working (scheduled_plan_id is null)
- The "Scheduled Downgrade" banner should NOT be showing now

Please confirm how you'd like to proceed with the test.
