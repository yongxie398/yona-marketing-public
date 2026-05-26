# Plan: Fix Empty shopify_status and shopify_capped_amount Fields

## Problem Summary

The `subscriptions` table has two fields that are empty (NULL) for store `c0bd2655-f86e-4441-bf59-a7080e72f3e5`:
- `shopify_status` - Should store the Shopify subscription status (e.g., 'ACTIVE', 'PENDING')
- `shopify_capped_amount` - Should store the usage billing cap amount (e.g., $500.00)

## Root Cause Analysis

### 1. Database Schema vs SQLAlchemy Model Mismatch

**Database Schema (Alembic migration exists):**
- File: `backend/alembic/versions/5c411b6ffeb9_add_missing_columns_and_tables.py`
- Lines 100-103: Columns `shopify_capped_amount` and `shopify_status` are added via Alembic migration

**SQLAlchemy Model (Fields MISSING):**
- File: `backend/app/models/billing.py`
- The `Subscription` class (lines 27-49) does NOT include these fields:
  - Missing: `shopify_status`
  - Missing: `shopify_capped_amount`
  - Missing: `shopify_balance_used`
  - Missing: `trial_ends_at`

### 2. Code Does Not Populate These Fields

**In `shopify_billing_service.py` (activate_app_subscription function, lines 580-590):**
```python
if subscription:
    subscription.shopify_subscription_id = subscription_id
    subscription.shopify_recurring_charge_id = subscription_id
    subscription.shopify_line_item_id = usage_line_item_id
    subscription.status = status.lower() if status else "pending"
    session.commit()
```
- The code sets `status` (local status) but NOT `shopify_status` (Shopify's status)
- The code does NOT set `shopify_capped_amount` from the pricing details

**In `shopify_webhooks.py` (handle_subscription_update function, lines 147-172):**
- Updates `status`, `shopify_subscription_id`, `current_period_start/end`
- Does NOT update `shopify_status` or `shopify_capped_amount`

## Impact Analysis

### Current Impact: LOW (but potential issues)

**1. Billing Logic Does NOT Rely on These Database Fields**
- The actual billing logic (`check_charge_status`, `create_usage_charge`, etc.) fetches fresh data directly from Shopify's GraphQL API every time
- It uses `get_app_subscription()` which queries Shopify directly for `capped_amount`, `balance_used`, `balance_remaining`, and `status`
- See `shopify_billing_service.py:1044-1075` for `check_charge_status()` implementation

**2. No Direct Business Logic Impact Currently**
- Revenue share charges are created successfully because the code checks Shopify API directly, not the database
- The `can_create_usage_charge` decision is based on live Shopify API data

### Potential/Future Impact: MEDIUM

**1. Data Inconsistency Issues**
- Database doesn't reflect actual Shopify subscription state
- Could cause confusion when debugging or reporting
- Analytics/queries on these fields will return incorrect results

**2. Missing Monitoring/Alerting Capabilities**
- Cannot query database to find subscriptions nearing their cap
- Cannot track historical changes to capped amounts
- Cannot detect status mismatches between local DB and Shopify

**3. Future Features May Break**
- Any feature that relies on these database fields (e.g., dashboard showing cap usage, alerts for nearing limits) will not work
- Background jobs that check subscription status from DB will see NULL values

**4. The `fix_capped_amount.py` Script Exists for a Reason**
- The script at `backend/scripts/fix_capped_amount.py` was created to manually fix this exact issue
- This suggests the fields were intended to be used but were never properly integrated

## Implementation Plan

### Step 1: Add Missing Fields to SQLAlchemy Model

File: `backend/app/models/billing.py`

Add to the `Subscription` class:
```python
shopify_status = Column(String(50), nullable=True)
shopify_capped_amount = Column(Numeric(10, 2), nullable=True)
shopify_balance_used = Column(Numeric(10, 2), nullable=True)
trial_ends_at = Column(DateTime(timezone=True), nullable=True)
```

### Step 2: Update Shopify Billing Service to Populate Fields

File: `backend/app/services/shopify_billing_service.py`

In `activate_app_subscription` function (around line 583-590):
- Extract `capped_amount` from `pricing_details` when processing AppUsagePricing
- Set `subscription.shopify_status = status` (the Shopify status)
- Set `subscription.shopify_capped_amount = capped_amount`

### Step 3: Update Shopify Webhook Handler

File: `backend/app/api/v1/endpoints/shopify_webhooks.py`

In `handle_subscription_update` function (around line 147-172):
- Set `subscription.shopify_status = status` from webhook payload
- Extract and set `shopify_capped_amount` if available in webhook data

### Step 4: Backfill Existing Data

Run the existing fix script to populate the missing data for the affected store:
```bash
cd backend
python scripts/fix_capped_amount.py
```

Or manually update via SQL:
```sql
UPDATE subscriptions
SET shopify_capped_amount = 500.00,
    shopify_status = 'ACTIVE'
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

## Files to Modify

1. `backend/app/models/billing.py` - Add missing SQLAlchemy model fields
2. `backend/app/services/shopify_billing_service.py` - Populate fields on subscription activation
3. `backend/app/api/v1/endpoints/shopify_webhooks.py` - Populate fields on webhook updates

## Verification Steps

1. After code changes, create a new subscription and verify fields are populated
2. Run the query to confirm the fix:
   ```sql
   SELECT shopify_status, shopify_capped_amount 
   FROM subscriptions 
   WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
   ```
3. Expected result:
   - `shopify_status` = 'ACTIVE'
   - `shopify_capped_amount` = 500.00 (or the configured cap amount)

## Recommendation

**Priority: MEDIUM** - While this doesn't break current billing functionality, it:
1. Creates data inconsistency that could confuse debugging
2. Prevents future features from working (dashboards, alerts, reporting)
3. Should be fixed to maintain data integrity

**Suggested Action:**
1. **Short-term:** Run the SQL update to fix the immediate data issue for the affected store
2. **Medium-term:** Implement the code changes to ensure future subscriptions are populated correctly
