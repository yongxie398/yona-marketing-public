# Downgrade Snapshot - BEFORE Action
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
## Timestamp: 2026-04-22 (Current State)

---

## Current Subscription State

| Field | Value |
|-------|-------|
| subscription_id | fd8efe0a-3564-4112-9f01-da7331c91aee |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b |
| plan_name | Growth |
| plan_slug | growth |
| plan_price | $19.00 |
| shopify_subscription_id | 35982475552 |
| status | active |
| current_period_start | 2026-04-22T10:42:37.000Z |
| current_period_end | 2026-05-22T10:42:37.000Z |
| scheduled_plan_id | null |
| scheduled_plan_name | null |
| scheduled_change_date | null |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| pending_downgrade_plan_name | null |
| pending_downgrade_created_at | null |
| created_at | 2026-04-11T09:18:21.944Z |
| updated_at | 2026-04-22T15:47:02.285Z |

---

## Expected State After Downgrade

### Phase 1: After Initial API Call (Before Merchant Approval)
| Field | Expected Value |
|-------|----------------|
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (Growth) |
| shopify_subscription_id | 35982475552 (unchanged) |
| pending_downgrade | true |
| pending_downgrade_plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c (Starter) |
| scheduled_plan_id | null |
| scheduled_change_date | null |

### Phase 2: After Merchant Approval (Webhook Processing)
| Field | Expected Value |
|-------|----------------|
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (Growth) |
| shopify_subscription_id | 35982475552 (unchanged) |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| scheduled_plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c (Starter) |
| scheduled_change_date | 2026-05-22T10:42:37.000Z (current_period_end) |

---

## Plan Details for Reference

**Current Plan (Growth):**
- id: cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b
- price: $19.00/month
- revenue_share: 5%

**Target Plan (Starter):**
- id: 4961ace7-8048-49ee-96ef-5255e721e69c
- price: $0.00/month
- revenue_share: 8%
- free_tier: $200

---

## Ready for Downgrade Test

Please trigger the downgrade action. After you do, I will:
1. Query the database to get the actual state
2. Compare actual vs expected state
3. Identify any gaps or issues
4. Report the findings
