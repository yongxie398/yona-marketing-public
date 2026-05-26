# Downgrade Inspection Results
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
## Execution Time: 2026-04-22 18:42:53

---

## 1. ERROR ANALYSIS

### Error Log
```
2026-04-22 18:42:53,903 - app.api.v1.endpoints.shopify_webhooks - ERROR - [WEBHOOK] Subscription not found for Shopify ID:
```

### Root Cause Analysis

**The Problem:**
The webhook received a new Shopify subscription ID from Shopify (because the downgrade created a new subscription), but the webhook handler failed to find it in the database.

**Expected Flow vs Actual Flow:**

| Step | Expected | Actual |
|------|----------|--------|
| 1. Downgrade API called | Sets `pending_downgrade=true` | ✅ Should be done |
| 2. Shopify creates new subscription | New subscription ID generated | ✅ Happened |
| 3. Webhook received | Should find existing subscription by store_id | ❌ Failed - looked up by new Shopify ID |
| 4. Plan change handling | Should update existing subscription with new data | ❌ Subscription not found |

**The Issue in Code:**

In `shopify_webhooks.py:L157-L182`:
```python
# 2. Find subscription by Shopify ID
subscription = session.query(Subscription).filter(
    Subscription.shopify_subscription_id == shopify_subscription_id  # NEW ID not in DB!
).first()

# 3. Handle plan change (new subscription ID for existing store)
if not subscription and status == "active":
    existing_subscription = session.query(Subscription).filter(
        Subscription.store_id == store.id,
        Subscription.status.in(["pending", "active", "pausing", "paused"])
    ).first()
    
    if existing_subscription:
        # This SHOULD handle it but may have issues
        subscription = await SubscriptionManagementService.handle_plan_change(...)
```

**Why It Failed:**
1. The webhook received a NEW Shopify subscription ID (from the downgrade)
2. The lookup by `shopify_subscription_id` failed (expected - it's a new ID)
3. The fallback to `handle_plan_change` may have failed because:
   - The store lookup may have failed
   - The existing subscription query may have returned no results
   - An exception may have occurred in `handle_plan_change`

---

## 2. VERIFICATION QUERIES TO RUN

Please run these queries to check the current state:

### Query 1: Check Subscription State
```sql
SELECT 
    id,
    store_id,
    plan_id,
    shopify_subscription_id,
    status,
    pending_downgrade,
    pending_downgrade_plan_id,
    scheduled_plan_id,
    scheduled_change_date,
    current_period_start,
    current_period_end,
    created_at,
    updated_at
FROM subscriptions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC
LIMIT 5;
```

### Query 2: Check Store Domain
```sql
SELECT 
    id,
    domain,
    myshopify_domain,
    access_token IS NOT NULL as has_access_token
FROM stores
WHERE id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

### Query 3: Check Recent Audit Logs
```sql
SELECT 
    action,
    store_id,
    details,
    created_at
FROM audit_logs
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC
LIMIT 10;
```

---

## 3. EXPECTED VS ACTUAL STATE COMPARISON

### Before Downgrade (Snapshot)
| Field | Value |
|-------|-------|
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (Growth) |
| shopify_subscription_id | 35980935456 |
| pending_downgrade | false |
| scheduled_plan_id | null |

### Expected After Phase 1 (Initial API Call)
| Field | Expected Value |
|-------|----------------|
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (Growth) |
| shopify_subscription_id | 35980935456 (unchanged) |
| pending_downgrade | true |
| pending_downgrade_plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c (Starter) |
| scheduled_plan_id | null |
| scheduled_change_date | null |

### Expected After Phase 3 (Callback - if it worked)
| Field | Expected Value |
|-------|----------------|
| plan_id | cfdb0e30-fa0d-4f7c-be53-64fa6c4cdc6b (Growth) |
| shopify_subscription_id | 35980935456 (unchanged) |
| pending_downgrade | false |
| pending_downgrade_plan_id | null |
| scheduled_plan_id | 4961ace7-8048-49ee-96ef-5255e721e69c (Starter) |
| scheduled_change_date | 2026-05-22T09:44:56.000Z |

---

## 4. GAPS IDENTIFIED

1. **Webhook Lookup Issue**: The webhook handler looks up by `shopify_subscription_id` first, which fails for new subscriptions created during downgrades.

2. **Missing Error Context**: The error log shows empty Shopify ID: `Subscription not found for Shopify ID:` - this suggests the ID may be empty or null in the webhook payload.

3. **Potential Race Condition**: The webhook may have been received before the `pending_downgrade` flag was set in Phase 1.

4. **Callback vs Webhook Confusion**: The downgrade flow expects a callback (`/billing/shopify-callback?action=downgrade`) but a webhook was received instead. These are different mechanisms:
   - **Callback**: HTTP redirect from Shopify after user approval (handled in billing.py)
   - **Webhook**: Async notification from Shopify about subscription changes (handled in shopify_webhooks.py)

---

## 5. RECOMMENDED NEXT STEPS

1. **Run the verification queries** above to see the actual current state
2. **Check if the callback was processed** - look for logs related to `shopify-callback?action=downgrade`
3. **Verify the webhook payload** - check what data Shopify sent in the webhook
4. **Check if there are multiple subscriptions** for this store now
5. **Review the downgrade callback handler** in billing.py:L1248-L1373 to see if it was triggered

---

## 6. CRITICAL QUESTIONS

1. Did the merchant actually approve the downgrade in Shopify admin?
2. Was the callback URL (`/api/v1/billing/shopify-callback?shop={shop_domain}&action=downgrade`) called?
3. What is the NEW Shopify subscription ID that was created?
4. Is the subscription still in `pending_downgrade=true` state?

Please run the verification queries and share the results so I can determine the exact gap and recommend a fix.
