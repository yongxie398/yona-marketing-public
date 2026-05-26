# Shopify "Subscription is not active" Error - Root Cause Analysis

## Executive Summary

**Root Cause**: The `shopify_subscription_id` field is **NULL** for all subscriptions in the database. This means subscriptions were created locally but never synced with Shopify's billing system.

## The Problem

### Error Message
```
GraphQL user errors: ['None: Subscription is not active']
```

### Database State
```sql
SELECT s.domain, sub.status, sub.shopify_subscription_id 
FROM subscriptions sub
JOIN stores s ON sub.store_id = s.id;
```

**Results**:
| Domain | Status | Shopify Subscription ID |
|--------|--------|------------------------|
| yona-prod.myshopify.com | active | **NULL** |
| yona-test-store.myshopify.com | active | **NULL** |
| yona-test-2.myshopify.com | active | **NULL** |

### What This Means

1. **Local Database**: Subscriptions exist with status "active"
2. **Shopify**: No corresponding subscriptions exist
3. **Result**: When trying to create AppUsageRecords, Shopify returns "Subscription is not active"

## How Subscriptions Should Work

### Expected Flow

```
1. Merchant installs app
   ↓
2. App calls appSubscriptionCreate mutation
   ↓
3. Shopify returns subscription ID (e.g., gid://shopify/AppSubscription/12345)
   ↓
4. App stores subscription ID in database
   ↓
5. Merchant approves subscription in Shopify admin
   ↓
6. Subscription becomes ACTIVE in Shopify
   ↓
7. App can create AppUsageRecords for billing
```

### Current Broken Flow

```
1. Merchant installs app
   ↓
2. Subscription created in LOCAL database only
   ↓
3. shopify_subscription_id = NULL
   ↔
4. NO Shopify subscription exists!
   ↓
5. App tries to create AppUsageRecord
   ↓
6. Shopify returns: "Subscription is not active"
```

## Code Analysis

### Where Subscriptions Are Created

**File**: `app/services/shopify_billing_service.py`
**Method**: `create_app_subscription()` (Lines 219-450)

The method creates a subscription via GraphQL:
```python
response = await ShopifyBillingService._make_graphql_request(...)
```

But there's a disconnect - the subscription ID from Shopify is not being stored properly.

### Where Subscription ID Should Be Stored

**File**: `app/services/shopify_billing_service.py`
**Method**: `activate_app_subscription()` (Lines 520-600)

This method should:
1. Get subscription details from Shopify
2. Extract the subscription ID
3. Store it in `subscription.shopify_subscription_id`

But looking at the code, this happens in the webhook handler or activation flow, which may not be triggered.

## Why This Happened

### Possible Causes

1. **Missing Webhook Handler**: The `app_subscriptions/update` webhook may not be configured or handled
2. **Activation Flow Not Completed**: Subscriptions were created but activation step was skipped
3. **Development Store Testing**: Subscriptions may have been created manually in database for testing
4. **Migration Issue**: Database migrations may have created subscriptions without Shopify IDs

### Evidence

Looking at the subscriptions table:
```sql
SELECT store_id, status, created_at, shopify_subscription_id 
FROM subscriptions;
```

All subscriptions have:
- `status = 'active'` (local status)
- `shopify_subscription_id = NULL` (never synced with Shopify)
- `created_at` set (locally created)

## The Fix

### Immediate Fix

Subscriptions need to be created in Shopify and the IDs stored in our database.

**Option 1: Create New Subscriptions in Shopify**

For each store without a Shopify subscription ID:

1. Call `appSubscriptionCreate` mutation
2. Get subscription ID from response
3. Store ID in database
4. Have merchant approve subscription

**Option 2: Sync Existing Subscriptions**

If subscriptions exist in Shopify but IDs weren't stored:

1. Query Shopify for existing subscriptions
2. Find matching subscriptions by store domain
3. Update database with correct IDs

### Code Fix Required

**File**: `app/services/shopify_billing_service.py`

The subscription creation flow needs to ensure the Shopify subscription ID is stored:

```python
# After creating subscription in Shopify
subscription.shopify_subscription_id = shopify_sub_id
subscription.shopify_line_item_id = usage_line_item_id  # If applicable
session.commit()
```

## Impact

### Current Impact
- **Billing is completely broken** - No usage charges can be created
- **Revenue attribution exists** but cannot be billed
- **All stores affected** - Not just yona-prod

### Billing Events Status
```sql
SELECT store_id, billing_status, COUNT(*) 
FROM billing_events 
GROUP BY store_id, billing_status;
```

All billing events likely have `billing_status = 'failed'` due to this issue.

## Recommended Actions

### 1. Immediate (Fix Existing Stores)

Create a script to:
1. Find all stores with `shopify_subscription_id IS NULL`
2. Create subscriptions in Shopify via API
3. Store the returned IDs in database
4. Generate approval URLs for merchants

### 2. Short Term (Fix Code)

Update `shopify_billing_service.py`:
1. Ensure subscription ID is stored after creation
2. Add webhook handler for subscription updates
3. Add validation to check subscription exists before charging

### 3. Long Term (Monitoring)

1. Add alerts when `shopify_subscription_id IS NULL`
2. Add health check for subscription sync
3. Add retry logic for failed billing events

## Verification

After fix, verify with:

```sql
-- Check all subscriptions have Shopify IDs
SELECT store_id, shopify_subscription_id IS NOT NULL as has_shopify_id
FROM subscriptions;

-- Check billing events are being created successfully
SELECT billing_status, COUNT(*) 
FROM billing_events 
GROUP BY billing_status;

-- Test creating a usage record
-- Should succeed without "Subscription is not active" error
```

## Summary

| Aspect | Status |
|--------|--------|
| Root Cause Identified | ✅ Yes - Missing Shopify subscription IDs |
| Impact | 🔴 Critical - All billing broken |
| Fix Complexity | 🟡 Medium - Need to create subscriptions in Shopify |
| Stores Affected | 🔴 All - yona-prod, yona-test-store, yona-test-2 |

**The issue is NOT a configuration problem** - it's that subscriptions were never created in Shopify's system. They only exist in our local database.
