# Billing Issue Investigation Report

## Date: 2026-04-11
## Store: yona-prod.myshopify.com (c0bd2655-f86e-4441-bf59-a7080e72f3e5)

---

## Executive Summary

Multiple billing system issues have been identified and partially fixed. The main remaining issue is the Shopify "Subscription is not active" error when creating AppUsageRecords.

---

## Issues Found and Status

### 1. ✅ Campaign Execution - Missing Message Link (FIXED)

**Problem**: `campaign_execution.message_id` was NULL

**Fix Applied**:
- Modified `enhanced_ai_agent.py` `_execute_message()` to return `message_id`
- Modified `execute_scheduled_campaign()` to capture and return `message_id`

**Status**: Code fix applied. Will take effect for new campaigns.

---

### 2. ✅ Attribution Service - Wrong Foreign Key (FIXED)

**Problem**: Using `plan_id` instead of `subscription_id` in invoices

**Fix Applied** (in `attribution_service.py`):
- Line 127: Added `sub.id as subscription_id` to SELECT
- Line 145: Updated variable unpacking
- Line 223: Changed to use `subscription_id`

**Status**: Fixed. Attribution now works correctly.

---

### 3. 🔴 Shopify "Subscription is not active" Error (INVESTIGATING)

**Problem**: Cannot create AppUsageRecord in Shopify

**Error**: `GraphQL user errors: ['None: Subscription is not active']`

**Investigation Results**:

#### Subscription Details (from database):
```
Subscription ID: fdf06cfa-261f-4dd3-a96e-6dc813785e5b
Local Status: active
Shopify Subscription ID: 35870507296
Shopify Line Item ID: gid://shopify/AppSubscriptionLineItem/35870507296?v=1&index=1
Shopify Capped Amount: $500.00 (was NULL, now fixed)
Period: 2026-03-26 to 2026-04-25
Is Expired: False
```

#### Billing Events:
```
Failed: 1 event ($111.25 fees)
Billing Event ID: 39fe2809-0df5-434f-9974-1f68782ef34f
Order: 7e4549a2-993d-4a90-b182-1c9035634d7c
Invoice Status: failed
Shopify Charge ID: None
```

#### Fix Applied:
- Set `shopify_capped_amount` to $500.00 (was NULL)

#### Remaining Possible Causes:
1. **Subscription status in Shopify is not "ACTIVE"** - could be PENDING, CANCELLED, EXPIRED, or FROZEN
2. **AppUsagePricing line item not properly configured** in Shopify
3. **Test mode mismatch** between subscription and charge attempt

---

### 4. ℹ️ Missing Billing Quotas Table (DOCUMENTED)

**Finding**: `store_billing_quotas` table doesn't exist

**Note**: `store_billing_summaries` table exists instead

**Impact**: Low - billing summaries table provides similar functionality

---

### 5. ✅ Schema Columns Verified

**Finding**: Both columns exist in subscriptions table:
- `shopify_line_item_id` (character varying(255))
- `shopify_capped_amount` (numeric(10,2))

**Status**: No schema mismatch

---

## Root Cause Analysis for Issue #3

### What We Know:
1. Subscription exists in database with Shopify IDs
2. Subscription period is valid (not expired)
3. shopify_capped_amount is now set ($500)
4. One billing event failed with "Subscription is not active" error

### What We Need to Verify:
1. **Actual subscription status in Shopify** - may not be "ACTIVE"
2. **AppUsagePricing configuration** - may be missing or misconfigured
3. **Test mode status** - subscription may be in test mode

### Recommended Next Steps:

#### Option 1: Query Shopify API Directly
```graphql
query GetSubscription($id: ID!) {
    node(id: $id) {
        ... on AppSubscription {
            id
            name
            status
            test
            currentPeriodEnd
            lineItems {
                id
                plan {
                    pricingDetails {
                        __typename
                        ... on AppUsagePricing {
                            terms
                            cappedAmount {
                                amount
                                currencyCode
                            }
                        }
                    }
                }
            }
        }
    }
}
```
Variables: `{"id": "gid://shopify/AppSubscription/35870507296"}`

#### Option 2: Check Shopify Partner Dashboard
1. Log in to Shopify Partner Dashboard
2. Find the app
3. Go to "App installs" or "Billing"
4. Look for subscription with ID 35870507296
5. Check the actual status

#### Option 3: Retry the Failed Billing Event
After setting shopify_capped_amount, retry creating the AppUsageRecord to see if the error persists.

---

## SQL Queries for Further Investigation

### Check Subscription Status
```sql
SELECT 
    id,
    status,
    shopify_subscription_id,
    shopify_line_item_id,
    shopify_capped_amount,
    current_period_start,
    current_period_end,
    current_period_end < NOW() as is_expired
FROM subscriptions 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

### Check All Billing Events
```sql
SELECT 
    billing_status, 
    COUNT(*) as count,
    SUM(calculated_fee) as total_fees
FROM billing_events 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
GROUP BY billing_status;
```

### Check Failed Billing Event Details
```sql
SELECT 
    be.id,
    be.order_id,
    be.calculated_fee,
    be.created_at,
    be.shopify_usage_charge_id,
    i.status as invoice_status
FROM billing_events be
LEFT JOIN invoices i ON be.invoice_id = i.id
WHERE be.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND be.billing_status = 'failed';
```

---

## Fixes Applied Summary

| Issue | Status | Fix Applied |
|-------|--------|-------------|
| Campaign message link | ✅ Fixed | Code updated in enhanced_ai_agent.py |
| Attribution foreign key | ✅ Fixed | Code updated in attribution_service.py |
| Shopify capped amount | ✅ Fixed | Set to $500.00 in database |
| Subscription not active | 🔴 Investigating | Need Shopify API query or Partner Dashboard check |

---

## Recommendations

1. **Immediate**: Query Shopify API or check Partner Dashboard to verify subscription status
2. **Short-term**: If subscription is not ACTIVE, work with merchant to approve/renew
3. **Long-term**: Add monitoring for subscription status and alerting for billing failures

---

## Files Modified

1. `app/services/enhanced_ai_agent.py` - Fixed message_id return
2. `app/services/attribution_service.py` - Fixed subscription_id usage
3. `scripts/fix_capped_amount.py` - Set shopify_capped_amount to $500

---

## Next Action Required

**Verify subscription status in Shopify** to determine why it's reported as "not active" despite having valid IDs and period.
