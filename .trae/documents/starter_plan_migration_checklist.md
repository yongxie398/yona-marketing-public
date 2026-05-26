# Switching to Starter Plan - Database Impact Analysis

## Overview
This document provides a column-level checklist of all database tables and columns that would change when a store switches to the Starter plan (from Growth or during initial onboarding).

## Plan Configuration (Reference)

| Plan | slug | price_monthly | revenue_share_percentage | has_free_tier | free_tier_amount | first_month_free |
|------|------|---------------|-------------------------|---------------|------------------|------------------|
| Starter | starter | $0.00 | 8% | true | $200.00 | true |
| Growth | growth | $39.00 | 5% | false | $0.00 | false |

---

## Table-by-Table Column Checklist

### 1. `subscriptions` Table

**Primary table tracking store subscriptions.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `store_id` | UUID | No change | Foreign key to stores |
| `plan_id` | UUID | **CHANGED** → Starter plan UUID | `SELECT plan_id FROM subscriptions WHERE store_id = ?` |
| `shopify_subscription_id` | String(255) | May change if new Shopify subscription created | Check Shopify API or `shopify_subscription_id` column |
| `shopify_recurring_charge_id` | String(255) | May change if new Shopify subscription created | Check `shopify_recurring_charge_id` column |
| `shopify_line_item_id` | String(255) | May change if new subscription line item created | Check `shopify_line_item_id` column |
| `status` | String(20) | No change (remains 'active') | `SELECT status FROM subscriptions WHERE store_id = ?` |
| `billing_cycle` | String(20) | No change | Check `billing_cycle` column |
| `current_period_start` | DateTime | **UPDATED** → New period start | Check `current_period_start` column |
| `current_period_end` | DateTime | **UPDATED** → New period end | Check `current_period_end` column |
| `cancelled_at` | DateTime | No change (should be NULL) | `SELECT cancelled_at FROM subscriptions WHERE store_id = ?` |
| `pause_start` | DateTime | No change | Check `pause_start` column |
| `pause_end` | DateTime | No change | Check `pause_end` column |
| `scheduled_plan_id` | UUID | **CLEARED** → NULL | `SELECT scheduled_plan_id FROM subscriptions WHERE store_id = ?` |
| `scheduled_change_date` | DateTime | **CLEARED** → NULL | `SELECT scheduled_change_date FROM subscriptions WHERE store_id = ?` |
| `pending_cancellation` | Boolean | No change (should be false) | `SELECT pending_cancellation FROM subscriptions WHERE store_id = ?` |
| `pending_cancellation_created_at` | DateTime | No change | Check `pending_cancellation_created_at` column |
| `pending_downgrade` | Boolean | **CLEARED** → false | `SELECT pending_downgrade FROM subscriptions WHERE store_id = ?` |
| `pending_downgrade_plan_id` | UUID | **CLEARED** → NULL | `SELECT pending_downgrade_plan_id FROM subscriptions WHERE store_id = ?` |
| `pending_downgrade_created_at` | DateTime | **CLEARED** → NULL | `SELECT pending_downgrade_created_at FROM subscriptions WHERE store_id = ?` |
| `created_at` | DateTime | No change | Original creation timestamp |
| `updated_at` | DateTime | **UPDATED** → Current timestamp | `SELECT updated_at FROM subscriptions WHERE store_id = ?` |

**Verification Query:**
```sql
SELECT 
    s.id,
    s.store_id,
    s.plan_id,
    p.slug as plan_slug,
    p.price_monthly,
    p.revenue_share_percentage,
    s.status,
    s.scheduled_plan_id,
    s.pending_downgrade,
    s.current_period_start,
    s.current_period_end,
    s.updated_at
FROM subscriptions s
JOIN plans p ON s.plan_id = p.id
WHERE s.store_id = '<STORE_UUID>';
```

---

### 2. `plans` Table (Reference Data)

**Static reference table - no changes during plan switch.**

| Column | Data Type | Starter Plan Value | Growth Plan Value |
|--------|-----------|-------------------|-------------------|
| `id` | UUID | (unique UUID) | (unique UUID) |
| `name` | String(100) | "Starter" | "Growth" |
| `slug` | String(100) | "starter" | "growth" |
| `description` | Text | Plan description | Plan description |
| `price_monthly` | Numeric(10,2) | 0.00 | 39.00 |
| `revenue_share_percentage` | Numeric(5,2) | 8.00 | 5.00 |
| `first_month_free` | Boolean | true | false |
| `has_free_tier` | Boolean | true | false |
| `free_tier_amount` | Numeric(12,2) | 200.00 | 0.00 |
| `is_active` | Boolean | true | true |
| `is_recommended` | Boolean | true | false |
| `features` | Text | JSON features list | JSON features list |

**Verification Query:**
```sql
SELECT * FROM plans WHERE slug IN ('starter', 'growth');
```

---

### 3. `billing_events` Table

**Tracks revenue attribution and fee calculations.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `tenant_id` | UUID | No change | Foreign key |
| `store_id` | UUID | No change | Foreign key |
| `order_id` | UUID | No change | Foreign key |
| `message_id` | UUID | No change | Foreign key |
| `invoice_id` | UUID | No change | Foreign key |
| `revenue_amount` | Numeric(12,2) | No change (historical data) | Historical attributed revenue |
| `fee_percentage` | Numeric(5,2) | **NEW EVENTS** → 8% | New events use Starter fee % |
| `calculated_fee` | Numeric(12,2) | **NEW EVENTS** → revenue × 8% | Check calculation |
| `free_tier_used` | Numeric(12,2) | **NEW EVENTS** → Up to $200 | Tracks free tier consumption |
| `billable_revenue` | Numeric(12,2) | **NEW EVENTS** → revenue - free_tier | Revenue after free tier |
| `plan_type` | String(20) | **NEW EVENTS** → "starter" | `SELECT plan_type FROM billing_events WHERE store_id = ? ORDER BY created_at DESC LIMIT 1` |
| `attribution_window_days` | Integer | No change | Default 7 days |
| `billing_status` | String(20) | No change | Status tracking |
| `billed_at` | DateTime | No change | When billed |
| `retry_count` | Integer | No change | Retry tracking |
| `last_retry_at` | DateTime | No change | Last retry timestamp |
| `shopify_usage_charge_id` | String(255) | No change | Shopify charge ID |
| `created_at` | DateTime | No change | Event creation time |
| `metrics_updated` | Boolean | No change | Metrics flag |

**Verification Query:**
```sql
SELECT 
    be.id,
    be.revenue_amount,
    be.fee_percentage,
    be.calculated_fee,
    be.free_tier_used,
    be.billable_revenue,
    be.plan_type,
    be.created_at
FROM billing_events be
WHERE be.store_id = '<STORE_UUID>'
ORDER BY be.created_at DESC
LIMIT 10;
```

---

### 4. `store_billing_summaries` Table

**Aggregated billing data per billing period.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `store_id` | UUID | No change | Foreign key |
| `billing_period_start` | DateTime | **NEW RECORD** → Period start | Check period dates |
| `billing_period_end` | DateTime | **NEW RECORD** → Period end | Check period dates |
| `total_recovered_revenue` | Numeric(12,2) | **NEW RECORD** → Accumulated | Aggregated revenue |
| `free_tier_remaining` | Numeric(12,2) | **NEW RECORD** → Starts at $200 | `SELECT free_tier_remaining FROM store_billing_summaries WHERE store_id = ? ORDER BY created_at DESC LIMIT 1` |
| `billable_revenue` | Numeric(12,2) | **NEW RECORD** → Calculated | Revenue after free tier |
| `calculated_fee` | Numeric(12,2) | **NEW RECORD** → billable × 8% | Calculated fee |
| `ai_messages_sent` | Integer | **NEW RECORD** → Count | Message count |
| `ai_cost_incurred` | Numeric(10,2) | **NEW RECORD** → AI costs | AI cost tracking |
| `emails_sent` | Integer | **NEW RECORD** → Count | Email count |
| `status` | String(20) | **NEW RECORD** → "open" | Status |
| `invoice_id` | UUID | **NEW RECORD** → NULL initially | Links to invoice |
| `created_at` | DateTime | **NEW RECORD** → Current timestamp | Creation time |
| `updated_at` | DateTime | **NEW RECORD** → Current timestamp | Last update |

**Verification Query:**
```sql
SELECT 
    sbs.id,
    sbs.billing_period_start,
    sbs.billing_period_end,
    sbs.total_recovered_revenue,
    sbs.free_tier_remaining,
    sbs.billable_revenue,
    sbs.calculated_fee,
    sbs.status,
    sbs.created_at
FROM store_billing_summaries sbs
WHERE sbs.store_id = '<STORE_UUID>'
ORDER BY sbs.created_at DESC
LIMIT 5;
```

---

### 5. `store_billing_quotas` Table

**AI cost control and budget tracking.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `store_id` | UUID | No change | Foreign key |
| `monthly_budget` | Numeric(10,2) | No change (per-store config) | Default $10 |
| `current_monthly_spent` | Numeric(10,2) | **RESET** → 0 on new period | `SELECT current_monthly_spent FROM store_billing_quotas WHERE store_id = ?` |
| `current_monthly_recovered` | Numeric(12,2) | **TRACKS** → Accumulated | Recovered revenue tracking |
| `reset_date` | DateTime | **UPDATED** → Next reset date | `SELECT reset_date FROM store_billing_quotas WHERE store_id = ?` |
| `created_at` | DateTime | No change | Original creation |
| `updated_at` | DateTime | **UPDATED** → Current timestamp | Last update |

**Verification Query:**
```sql
SELECT 
    sbq.id,
    sbq.monthly_budget,
    sbq.current_monthly_spent,
    sbq.current_monthly_recovered,
    sbq.reset_date,
    sbq.updated_at
FROM store_billing_quotas sbq
WHERE sbq.store_id = '<STORE_UUID>';
```

---

### 6. `stores` Table

**Core store information.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `tenant_id` | UUID | No change | Foreign key |
| `platform` | String(50) | No change | "shopify" |
| `platform_store_id` | String(255) | No change | Shopify store ID |
| `domain` | String(255) | No change | Store domain |
| `currency` | String(3) | No change | Store currency |
| `brand_tone` | String(50) | No change | AI tone setting |
| `onboarding_complete` | Boolean | No change | Onboarding status |
| `onboarding_step` | String(50) | No change | Current step |
| `status` | String(20) | No change | "active" |
| `installed_at` | DateTime | No change | Installation date |
| `frequency_caps` | JSON | No change | Message frequency |
| `paused` | Boolean | **SET** → false (resumes if paused) | `SELECT paused FROM stores WHERE id = ?` |
| `config_updated_at` | DateTime | **UPDATED** → Current timestamp | Config change tracking |
| `created_at` | DateTime | No change | Creation timestamp |
| `name` | String(255) | No change | Store name |
| `access_token` | String(500) | No change | Shopify token |
| `hmac_secret` | String(500) | No change | Security |
| `email` | String(255) | No change | Store email |
| `customer_email` | String(255) | No change | Customer email |
| `timezone` | String(50) | No change | Store timezone |
| `myshopify_domain` | String(255) | No change | Shopify domain |
| `shop_owner` | String(255) | No change | Owner name |
| `money_format` | String(50) | No change | Currency format |
| `plan_display_name` | String(100) | **UPDATED** → "Starter" | `SELECT plan_display_name FROM stores WHERE id = ?` |
| `first_sale_recovered` | Boolean | No change | First sale flag |
| `first_sale_celebration_shown` | Boolean | No change | Celebration flag |
| `first_sale_amount` | Numeric(10,2) | No change | First sale amount |
| `first_sale_customer_name` | String(255) | No change | Customer name |
| `first_sale_recovery_time` | String(100) | No change | Recovery time |
| `first_sale_campaign` | String(100) | No change | Campaign name |
| `first_sale_recovered_at` | DateTime | No change | Recovery timestamp |
| `first_sale_celebration_shown_at` | DateTime | No change | Celebration timestamp |
| `checkout_settings_verified_at` | DateTime | No change | Verification timestamp |
| `uninstalled_at` | DateTime | No change | Uninstall timestamp |

**Verification Query:**
```sql
SELECT 
    s.id,
    s.domain,
    s.paused,
    s.plan_display_name,
    s.config_updated_at,
    s.status
FROM stores s
WHERE s.id = '<STORE_UUID>';
```

---

### 7. `invoices` Table

**Invoice records for billing periods.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | **NEW RECORD** → New invoice | Primary key |
| `store_id` | UUID | **NEW RECORD** → Store UUID | Foreign key |
| `subscription_id` | UUID | **NEW RECORD** → Subscription UUID | Foreign key |
| `shopify_usage_charge_id` | String(255) | **NEW RECORD** → Shopify charge ID | Shopify reference |
| `shopify_recurring_charge_id` | String(255) | **NEW RECORD** → May be NULL for Starter | Shopify reference |
| `shopify_billing_on` | DateTime | **NEW RECORD** → Billing date | Billing timestamp |
| `shopify_billing_period_end` | DateTime | **NEW RECORD** → Period end | Period tracking |
| `shopify_billed_at` | DateTime | **NEW RECORD** → NULL initially | When Shopify bills |
| `shopify_invoice_id` | String(255) | **NEW RECORD** → NULL initially | Shopify invoice ID |
| `number` | String(50) | **NEW RECORD** → Generated invoice number | Unique invoice number |
| `status` | String(20) | **NEW RECORD** → "pending" | Invoice status |
| `amount` | Numeric(10,2) | **NEW RECORD** → Calculated fee | Invoice amount |
| `currency` | String(3) | **NEW RECORD** → "USD" | Currency |
| `description` | Text | **NEW RECORD** → Description | Invoice description |
| `order_reference` | String(255) | **NEW RECORD** → Order reference | Order link |
| `recovered_amount` | Numeric(12,2) | **NEW RECORD** → Total recovered | Revenue amount |
| `fee_percentage` | Numeric(5,2) | **NEW RECORD** → 8.00 | Starter fee % |
| `created_at` | DateTime | **NEW RECORD** → Current timestamp | Creation time |
| `updated_at` | DateTime | **NEW RECORD** → Current timestamp | Last update |

**Verification Query:**
```sql
SELECT 
    i.id,
    i.number,
    i.status,
    i.amount,
    i.fee_percentage,
    i.recovered_amount,
    i.shopify_billing_period_end,
    i.shopify_billed_at,
    i.created_at
FROM invoices i
WHERE i.store_id = '<STORE_UUID>'
ORDER BY i.created_at DESC
LIMIT 5;
```

---

### 8. `cancellation_requests` Table

**Tracks cancellation survey data.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `store_id` | UUID | No change | Foreign key |
| `subscription_id` | UUID | No change | Foreign key |
| `reason_category` | String(50) | No change | Survey data |
| `reason_details` | Text | No change | Survey details |
| `experience_rating` | Integer | No change | Rating 1-5 |
| `nps_score` | Integer | No change | NPS 0-10 |
| `status` | String(20) | No change | Request status |
| `effective_date` | DateTime | No change | Cancellation date |
| `retention_offer_shown` | Boolean | No change | Offer tracking |
| `retention_offer_accepted` | Boolean | No change | Offer acceptance |
| `retention_offer_type` | String(50) | No change | Offer type |
| `created_at` | DateTime | No change | Creation time |
| `processed_at` | DateTime | No change | Processing time |
| `processed_by` | UUID | No change | Processor ID |

**Note:** No direct changes, but new cancellation requests may be created if user cancels.

---

### 9. `refund_requests` Table

**Tracks refund requests from merchants.**

| Column | Data Type | Changes on Starter Plan Switch | How to Check |
|--------|-----------|-------------------------------|--------------|
| `id` | UUID | No change | Primary key |
| `store_id` | UUID | No change | Foreign key |
| `invoice_id` | UUID | No change | Foreign key |
| `amount_requested` | Numeric(10,2) | No change | Request amount |
| `amount_approved` | Numeric(10,2) | No change | Approved amount |
| `currency` | String(3) | No change | Currency |
| `reason_category` | String(50) | No change | Reason category |
| `reason_details` | Text | No change | Details |
| `status` | String(20) | No change | Request status |
| `eligibility_status` | String(20) | No change | Eligibility |
| `shopify_refund_id` | String(255) | No change | Shopify ID |
| `shopify_credit_id` | String(255) | No change | Credit ID |
| `admin_notes` | Text | No change | Internal notes |
| `requested_by` | UUID | No change | Requester |
| `reviewed_by` | UUID | No change | Reviewer |
| `reviewed_at` | DateTime | No change | Review time |
| `completed_at` | DateTime | No change | Completion time |
| `processed_at` | DateTime | No change | Processing time |
| `created_at` | DateTime | No change | Creation time |
| `updated_at` | DateTime | No change | Last update |

**Note:** No direct changes during plan switch.

---

## Summary of Key Changes

### Immediate Changes (During Plan Switch)

1. **subscriptions table:**
   - `plan_id` → Starter plan UUID
   - `scheduled_plan_id` → NULL
   - `scheduled_change_date` → NULL
   - `pending_downgrade` → false
   - `pending_downgrade_plan_id` → NULL
   - `pending_downgrade_created_at` → NULL
   - `updated_at` → Current timestamp

2. **stores table:**
   - `plan_display_name` → "Starter"
   - `paused` → false (if resuming)
   - `config_updated_at` → Current timestamp

### Ongoing Changes (After Switch)

3. **billing_events table:**
   - New events use `fee_percentage` = 8%
   - New events use `plan_type` = "starter"
   - New events track `free_tier_used` up to $200

4. **store_billing_summaries table:**
   - New periods start with `free_tier_remaining` = $200

5. **invoices table:**
   - New invoices use `fee_percentage` = 8%

---

## Verification Checklist

Use these queries to verify a successful plan switch:

```sql
-- 1. Verify subscription plan
SELECT 
    s.id,
    p.slug as plan_slug,
    p.price_monthly,
    p.revenue_share_percentage,
    s.status,
    s.scheduled_plan_id IS NULL as scheduled_cleared,
    s.pending_downgrade = false as downgrade_cleared
FROM subscriptions s
JOIN plans p ON s.plan_id = p.id
WHERE s.store_id = '<STORE_UUID>';

-- 2. Verify store settings
SELECT 
    plan_display_name,
    paused,
    status
FROM stores
WHERE id = '<STORE_UUID>';

-- 3. Verify recent billing events use Starter rates
SELECT 
    plan_type,
    fee_percentage,
    COUNT(*) as event_count
FROM billing_events
WHERE store_id = '<STORE_UUID>'
  AND created_at > NOW() - INTERVAL '1 day'
GROUP BY plan_type, fee_percentage;

-- 4. Verify free tier is active
SELECT 
    free_tier_remaining,
    billable_revenue,
    calculated_fee
FROM store_billing_summaries
WHERE store_id = '<STORE_UUID>'
ORDER BY created_at DESC
LIMIT 1;
```

---

## Related Code Files

When switching to Starter plan, these files handle the logic:

1. **[billing_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/billing_service.py)** - `update_subscription_plan()` method
2. **[shopify_billing_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/shopify_billing_service.py)** - Shopify API integration
3. **[billing.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/v1/endpoints/billing.py)** - API endpoints for plan changes
4. **[subscription_sync_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/subscription_sync_service.py)** - State synchronization
5. **[billing_constants.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/core/billing_constants.py)** - Plan configuration constants
