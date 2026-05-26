# Attribution Bug Fix Report

## Issue Summary

**Problem**: Billing events were not being created for orders that should have been attributed to clicked messages.

**Root Cause**: Bug in `attribution_service.py` where `plan_id` was being used instead of `subscription_id` when creating invoices.

---

## The Bug

### Location
File: `app/services/attribution_service.py`
Lines: 126-142, 220

### Original Code (Buggy)
```python
# Line 126-128: Query was missing subscription_id
store_result = session.execute(
    text("""
        SELECT s.tenant_id, sub.plan_id, p.slug as plan_slug, 
               p.revenue_share_percentage, p.price_monthly, p.first_month_free,
               sub.created_at as subscription_started, sub.shopify_line_item_id
        FROM stores s
        ...
    """),
    ...
)

# Line 142: Unpacking didn't include subscription_id
tenant_id, plan_id, plan_slug, fee_percentage, price_monthly, first_month_free, subscription_started, shopify_line_item_id = store_row

# Line 220: Using plan_id instead of subscription_id
invoice = Invoice(
    store_id=store_id,
    subscription_id=plan_id if plan_id else None,  # BUG: should be subscription_id
    ...
)
```

### The Problem
The `invoices` table has a foreign key constraint:
```sql
subscription_id UUID REFERENCES subscriptions(id)
```

But the code was inserting `plan_id` (which references `plans.id`) instead of `subscription_id` (which references `subscriptions.id`).

This caused a foreign key violation error:
```
psycopg2.errors.ForeignKeyViolation: 
  键值对(subscription_id)=(cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b)没有在表"subscriptions"中出现.
```

---

## The Fix

### Changes Made

1. **Added `subscription_id` to the SELECT query** (Line 127):
```python
SELECT s.tenant_id, sub.id as subscription_id, sub.plan_id, p.slug as plan_slug,
       p.revenue_share_percentage, p.price_monthly, p.first_month_free,
       sub.created_at as subscription_started, sub.shopify_line_item_id
```

2. **Updated variable unpacking** (Line 145):
```python
tenant_id, subscription_id, plan_id, plan_slug, fee_percentage, price_monthly, first_month_free, subscription_started, shopify_line_item_id = store_row
```

3. **Fixed invoice creation** (Line 223):
```python
invoice = Invoice(
    store_id=store_id,
    subscription_id=subscription_id if subscription_id else None,  # FIXED
    ...
)
```

---

## Verification

### Test Case
- **Store**: c0bd2655-f86e-4441-bf59-a7080e72f3e5
- **Customer**: 0c0aaf31-57ac-4e71-bca8-05820a31ec1c
- **Clicked Message**: d1dddea8-4df1-47ce-84b1-c351708a94c6 (clicked on 2026-04-09)
- **Order**: 6977445527840 (placed on 2026-04-10, within 7-day window)
- **Expected**: Billing event and revenue attribution should be created

### Results After Fix

**Billing Event Created**:
```
Billing Event: 39fe2809-0df5-434f-9974-1f68782ef34f
  Order: 7e4549a2-993d-4a90-b182-1c9035634d7c
  Message: d1dddea8-4df1-47ce-84b1-c351708a94c6
  Revenue: 2225.00
  Fee: 111.25 (5% of revenue)
  Status: failed (Shopify charge failed, but attribution succeeded)
  Created: 2026-04-10 21:55:07
```

**Revenue Attribution Created**:
```
Attribution: 9a29a3e4-232b-4935-8fc3-427c691e12c9
  Order: 7e4549a2-993d-4a90-b182-1c9035634d7c
  Message: d1dddea8-4df1-47ce-84b1-c351708a94c6
  Amount: 2225.00
```

**Invoice Created**:
```
Invoice: 1ecc6eb2-b100-43a9-8000-9f623e2dfa56
  Number: INV-C0BD2655-20260410-0001
  Amount: $111.25
  Status: failed (due to Shopify API error)
```

---

## Impact

### Before Fix
- All attribution attempts failed with foreign key violation
- No billing events were created
- No revenue was being tracked
- Store billing summaries were incomplete

### After Fix
- Attribution works correctly
- Billing events are created
- Revenue is tracked and attributed to messages
- Store billing summaries are updated

---

## Additional Findings

During the investigation, we also discovered:

1. **campaign_execution.message_id is NULL** - This is a separate issue where the message_id is not being set when campaigns complete.

2. **store_billing_quotas was missing** - The store didn't have a billing quota record, which was auto-created during the attribution process.

---

## Files Modified

- `app/services/attribution_service.py` (Lines 127, 145, 223)

---

## Testing

Run the attribution test:
```bash
cd /path/to/backend
python test_attribution.py
```

Verify billing events:
```sql
SELECT * FROM billing_events 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';

SELECT * FROM revenue_attributions 
WHERE order_id = '7e4549a2-993d-4a90-b182-1c9035634d7c';
```

---

## Notes

- The Shopify charge failed with "Subscription is not active" error, but this is a separate issue with the Shopify billing setup.
- The attribution itself works correctly now - the order is properly attributed to the clicked message.
- The billing event status is "failed" due to the Shopify API error, but the attribution data is correctly recorded.
