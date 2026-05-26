# Plan Upgrade Inspection Document

## Store Under Inspection
- **Store ID:** `c0bd2655-f86e-4441-bf59-a7080e72f3e5`
- **Store Domain:** `yona-prod.myshopify.com`

---

## 1. Current State Snapshot (Before Upgrade)

### 1.1 Store Record (`stores`)
| Column | Current Value |
|--------|--------------|
| id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| domain | yona-prod.myshopify.com |
| myshopify_domain | yona-prod.myshopify.com |
| status | active |
| paused | false |
| onboarding_complete | true |
| onboarding_step | ai_live |
| plan_display_name | basic |
| created_at | 2026-03-17 07:55:07 |
| updated_at | 2026-04-25 10:37:48 |

### 1.2 Subscription Record (`subscriptions`)
| Column | Current Value |
|--------|--------------|
| id | fd8efe0a-3564-4112-9f01-da7331c91aee |
| store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c (Starter) |
| status | paused |
| current_period_start | 2026-04-25 10:37:36 |
| current_period_end | 2026-05-25 10:37:36 |
| cancelled_at | null |
| shopify_subscription_id | 35997122848 |
| shopify_recurring_charge_id | 35997122848 |
| shopify_line_item_id | gid://shopify/AppSubscriptionLineItem/35997122848?v=1&index=0 |
| shopify_status | CANCELLED |
| billing_cycle | monthly |
| scheduled_plan_id | null |
| scheduled_change_date | null |
| pause_start | 2026-04-25 11:08:04 |
| pause_end | 2026-04-25 11:08:04 |
| pending_cancellation | false |
| pending_downgrade | false |
| actual_billed_amount | 0.00 |
| original_subscription_started_at | 2026-04-15 10:00:00 |
| created_at | 2026-04-11 09:18:21 |
| updated_at | 2026-04-25 03:08:04 |

### 1.3 Current Plan (`plans`)
| Column | Value |
|--------|-------|
| id | 4961ace7-8048-49ee-96ef-5255e721e69c |
| name | Starter |
| slug | starter |
| price_monthly | 0.00 |
| revenue_share_percentage | 8.00 |
| first_month_free | true |
| has_free_tier | true |
| free_tier_amount | 200.00 |

### 1.4 Store Billing Summaries (`store_billing_summaries`)
| id | period_start | period_end | recovered_revenue | free_tier_remaining | billable_revenue | calculated_fee | status |
|----|-------------|-----------|-------------------|---------------------|------------------|----------------|--------|
| 546de6c1-... | 2026-04-25 10:24:28 | 2026-05-25 10:24:28 | 0.00 | 0.00 | 0.00 | 0.00 | open |
| 90f13be2-... | 2026-03-31 16:00:00 | 2026-04-29 16:00:00 | 6499.95 | 0.00 | 1999.95 | 137.50 | closed |

### 1.5 Store Billing Quota (`store_billing_quotas`)
| Column | Value |
|--------|-------|
| monthly_budget | 10.00 |
| current_monthly_spent | 0.00 |
| current_monthly_recovered | 0.00 |
| reset_date | 2026-04-25 10:24:29 |

---

## 2. Upgrade Flow Analysis

### 2.1 Entry Point
- **API Endpoint:** `POST /api/v1/billing/stores/{store_id}/upgrade`
- **File:** [billing.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py#L671-L792)

### 2.2 Flow Steps

#### Step 1: API Validation (billing.py)
1. Get subscription by store_id
2. Check subscription exists (404 if not)
3. Get current plan for audit logging
4. Get "growth" plan by slug (404 if not found)
5. Get store domain for callback URL
6. Call `BillingService.update_subscription_plan()`

#### Step 2: BillingService.update_subscription_plan() (billing_service.py)
1. Query subscription where store_id = ? AND status IN ('active', 'pending', 'pausing')
2. Query current plan and new plan
3. Determine is_upgrade = new_plan.price_monthly > current_plan.price_monthly
4. Call `ShopifyBillingService.update_app_subscription_plan()` with replacement_behavior="STANDARD"
5. Adjust free tier via CostControlService.set_free_tier()
6. Return action="immediate", confirmation_url

#### Step 3: ShopifyBillingService.update_app_subscription_plan() (shopify_billing_service.py)
1. Check if dev store (auto test mode)
2. Build GraphQL mutation `appSubscriptionCreate` with:
   - replacementBehavior: "STANDARD" (for upgrade = immediate proration)
   - lineItems: recurring pricing + usage pricing
3. Return confirmation_url, subscription_id

#### Step 4: Merchant Approves in Shopify
- Merchant clicks confirmation_url and approves in Shopify Admin
- Shopify redirects to callback URL: `/api/v1/billing/shopify-callback?shop={domain}&action=upgrade`

#### Step 5: Shopify Callback Handler (billing.py)
1. Find subscription by charge_id or store domain
2. Call `ShopifyBillingService.activate_app_subscription()`
3. In callback handler with action="upgrade":
   - The code does NOT have a specific `if action == "upgrade"` block for updating the database
   - The subscription state is updated via the generic `sync_from_shopify` or webhook handlers
   - Looking at the callback code (lines 1135-1603), there is NO explicit upgrade DB update block
   - The upgrade DB changes happen in the webhook handler or via SubscriptionSyncService

#### Step 6: Webhook Handler / SubscriptionSyncService
When Shopify sends app_subscription/update webhook or callback processes:
1. `SubscriptionSyncService.sync_from_shopify()` is called
2. Detects plan change from subscription name
3. Calls `SubscriptionSyncService.handle_plan_change()`
4. Calls `_apply_plan_change_core()` which:
   - Sets subscription.plan_id = new_plan_id
   - Clears scheduled_plan_id, scheduled_change_date
   - Updates current_period_start, current_period_end from Shopify
   - Updates shopify_subscription_id, shopify_recurring_charge_id
   - Sets status = "active", cancelled_at = null
   - Calls `BillingCycleManager.reset_for_plan_switch()` to archive old summary and create new one

### 2.3 Database Operations (Column-Level) During Upgrade

#### subscriptions table - READ operations:
- `store_id` (WHERE clause to find subscription)
- `status` (filter for active/pending/pausing)
- `plan_id` (to get current plan)
- `shopify_subscription_id` (to pass to Shopify API)
- `current_period_end` (for scheduling reference)

#### subscriptions table - WRITE operations (expected after upgrade):
| Column | Expected Change | Reason |
|--------|----------------|--------|
| plan_id | 4961ace7-... -> growth_plan_id | Switched to Growth plan |
| status | paused -> active | Subscription becomes active |
| current_period_start | Updated to new Shopify period start | New billing cycle from Shopify |
| current_period_end | Updated to new Shopify period end | New billing cycle from Shopify |
| shopify_subscription_id | Updated to new subscription ID | Shopify creates new subscription |
| shopify_recurring_charge_id | Updated to new charge ID | Backward compatibility |
| shopify_line_item_id | Updated to new line item ID | Usage billing line item |
| shopify_status | CANCELLED -> ACTIVE | Shopify status sync |
| cancelled_at | null (stays null) | Active subscription |
| scheduled_plan_id | null (stays null) | No pending schedule |
| scheduled_change_date | null (stays null) | No pending schedule |
| pending_downgrade | false (stays false) | Not a downgrade |
| updated_at | Updated to current time | Last modified timestamp |
| pause_start | null | Cleared on resume |
| pause_end | null | Cleared on resume |

#### store_billing_summaries table - WRITE operations:
| Operation | Details |
|-----------|---------|
| READ | Find open summary for store_id |
| UPDATE | Old summary status = "closed" |
| INSERT | New summary with: |
| | - billing_period_start = new subscription.current_period_start |
| | - billing_period_end = new subscription.current_period_end |
| | - total_recovered_revenue = 0 |
| | - free_tier_remaining = 0 (Growth has no free tier) |
| | - billable_revenue = 0 |
| | - calculated_fee = 0 |
| | - status = "open" |

#### store_billing_quotas table - WRITE operations:
| Column | Expected Change |
|--------|----------------|
| current_monthly_spent | Reset to 0 |
| current_monthly_recovered | Reset to 0 |
| reset_date | Updated to now |
| updated_at | Updated to now |

#### stores table - WRITE operations:
| Column | Expected Change |
|--------|----------------|
| updated_at | Updated to current time |

---

## 3. Expected State After Successful Upgrade

### 3.1 Subscription Record Expectations
| Column | Expected Value |
|--------|---------------|
| plan_id | {growth_plan_uuid} |
| status | active |
| current_period_start | New timestamp from Shopify |
| current_period_end | New timestamp from Shopify (start + 30 days) |
| shopify_subscription_id | New Shopify subscription ID |
| shopify_recurring_charge_id | Same as above |
| shopify_status | ACTIVE |
| pause_start | null |
| pause_end | null |
| updated_at | Current timestamp |

### 3.2 Growth Plan Details
| Column | Expected Value |
|--------|---------------|
| slug | growth |
| price_monthly | 19.00 |
| revenue_share_percentage | 5.00 |
| first_month_free | false |
| has_free_tier | false |
| free_tier_amount | 0.00 |

### 3.3 Billing Summary Expectations
- Old open summary (546de6c1-...) should be **closed**
- New summary should be **open** with:
  - free_tier_remaining = 0.00 (Growth has no free tier)
  - All revenue/cost counters reset to 0

---

## 4. Inspection Checklist (Execute After Upgrade)

### 4.1 Critical Checks
- [ ] subscription.plan_id changed from Starter to Growth
- [ ] subscription.status changed from "paused" to "active"
- [ ] subscription.shopify_status changed from "CANCELLED" to "ACTIVE"
- [ ] subscription.current_period_start updated to new value
- [ ] subscription.current_period_end updated to new value
- [ ] subscription.shopify_subscription_id updated to new ID
- [ ] subscription.pause_start is null
- [ ] subscription.pause_end is null
- [ ] subscription.updated_at is recent

### 4.2 Billing Summary Checks
- [ ] Previous open summary status = "closed"
- [ ] New open summary exists for store
- [ ] New summary.free_tier_remaining = 0 (Growth has no free tier)
- [ ] New summary.total_recovered_revenue = 0
- [ ] New summary.billable_revenue = 0
- [ ] New summary.calculated_fee = 0

### 4.3 Quota Checks
- [ ] store_billing_quotas.current_monthly_spent = 0
- [ ] store_billing_quotas.current_monthly_recovered = 0
- [ ] store_billing_quotas.reset_date is recent

### 4.4 Audit Checks
- [ ] Plan change audit log entry exists
- [ ] No pending_downgrade flags set
- [ ] No scheduled_plan_id set

---

## 5. Known Risks / Edge Cases

1. **Subscription is currently "paused"** - The upgrade endpoint searches for status IN ('active', 'pending', 'pausing'). If the subscription is "paused", it may not be found and return 404.
   - **Mitigation:** The store may need to be resumed first, or the code may need to handle paused subscriptions.

2. **Shopify subscription status is "CANCELLED"** - The shopify_status shows CANCELLED, which means Shopify may have already cancelled the subscription. Creating an upgrade may fail or create a new subscription entirely.

3. **No active/pausing subscription found** - If the subscription status is "paused" (not in the allowed list for update_subscription_plan), the upgrade will fail with "No active subscription found".

4. **Callback handler has no explicit upgrade block** - The callback code in billing.py does not have a dedicated `if action == "upgrade":` block to update the database. The upgrade state change relies on the webhook handler or the generic sync logic.
