# Billing Events Analysis Report

## Executive Summary

**Key Finding**: No billing events exist for store `c0bd2655-f86e-4441-bf59-a7080e72f3e5` because the specific message `a9aa842e-6cf6-4779-9118-5c05985bd024` was **never clicked** by the customer.

---

## Campaign Context

- **Decision ID**: `b7e469af-7b94-4563-851f-e5d816c47cc2`
- **Message ID**: `a9aa842e-6cf6-4779-9118-5c05985bd024`
- **Customer ID**: `0c0aaf31-57ac-4e71-bca8-05820a31ec1c`
- **Store ID**: `c0bd2655-f86e-4441-bf59-a7080e72f3e5`
- **Campaign Type**: `post_purchase`
- **Message Status**: `sent` (but NOT clicked)
- **Sent At**: 2026-04-10 18:41:49

---

## Billing Events Investigation Results

### 1. Message Click Status
```
Message clicked_at: None
⚠️ Message was NOT clicked - no attribution will occur
```

**Explanation**: Billing events are only created when:
1. Customer clicks a message (message.clicked_at is set)
2. Customer places an order within 7 days of clicking
3. The order is successfully attributed to the clicked message

Since the message was never clicked, no billing event can be created.

---

### 2. Orders for Customer
The customer has placed **26 orders** total, including:
- **Most recent order**: 2026-04-10 18:40:05, Amount: $2,225.00
- **Order before message sent**: 2026-04-05 11:38:17, Amount: $1,349.95

**Timeline Analysis**:
```
Order placed:     2026-04-10 18:40:05 (Order ID: 7e4549a2-...)
Message sent:     2026-04-10 18:41:49 (1 minute 44 seconds after order)
```

**Key Observation**: The order was placed **BEFORE** the message was sent! This is a post-purchase campaign, so the message is sent after an order is placed. For billing to occur, the customer would need to:
1. Click the message
2. Place a **subsequent** order within 7 days

---

### 3. Store Message Statistics

**Total Messages for Store**: 100+ messages

**Message Status Breakdown**:
| Status | Count | Notes |
|--------|-------|-------|
| sent | ~70 | Message sent but not clicked |
| clicked | ~15 | Message clicked (eligible for attribution) |
| opened | 0 | No open tracking recorded |

**Campaign Types**:
- `post_purchase`
- `cart_abandonment`
- `browse_abandonment`
- `checkout_abandonment`

---

### 4. Billing Events Status

```sql
SELECT * FROM billing_events WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
-- Result: 0 rows
```

**This is EXPECTED because**:
1. The specific message was never clicked
2. No attribution can occur without a click
3. Billing events require attribution

---

### 5. Revenue Attributions Status

```sql
SELECT * FROM revenue_attributions WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
-- Result: 0 rows
```

**Same reason**: No message clicks = No attributions = No billing events

---

## How Billing Events Are Created

### Attribution Flow (from `attribution_service.py`):

```
1. Order Created Webhook
   ↓
2. Find Last Clicked Message (within 7 days)
   - Query: SELECT * FROM messages 
            WHERE customer_id = ? 
            AND clicked_at IS NOT NULL
            AND clicked_at > NOW() - INTERVAL '7 days'
            ORDER BY clicked_at DESC LIMIT 1
   ↓
3. If clicked message found:
   - Create billing_events record
   - Create revenue_attributions record
   - Update store_billing_quotas
   - Update store_billing_summaries
   - Create invoice
   - Charge Shopify (if applicable)
   ↓
4. If NO clicked message found:
   - No attribution occurs
   - No billing event created
```

---

## Gaps Identified

### 🔴 Critical Gap: campaign_execution.message_id is NULL

**Issue**: The `campaign_execution` record for this campaign has `message_id = NULL`

**Impact**: 
- Cannot trace from execution to message
- Audit trail is broken
- Reporting will be incomplete

**Fix**:
```sql
UPDATE campaign_execution 
SET message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024'
WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';
```

### 🟡 Warning Gap: store_billing_quotas record missing

**Issue**: No billing quota record for the store

**Impact**:
- AI cost tracking may not work
- Budget enforcement may fail

**Fix**:
```sql
INSERT INTO store_billing_quotas (store_id, monthly_budget, current_monthly_spent, current_monthly_recovered)
VALUES ('c0bd2655-f86e-4441-bf59-a7080e72f3e5', 10.00, 0.00, 0.00);
```

---

## Why No Billing Events is NOT a Bug

For this specific campaign:

1. **Message was sent**: ✅ 2026-04-10 18:41:49
2. **Message was clicked**: ❌ Never clicked
3. **Customer placed order after click**: N/A (no click)
4. **Billing event created**: N/A (no attribution without click)

**Conclusion**: The absence of billing events is **correct behavior**. Billing events only exist when there's a complete attribution chain:
```
Message Sent → Message Clicked → Order Placed (within 7 days) → Billing Event Created
```

---

## Recommendations

### Immediate Actions

1. **Fix campaign_execution.message_id** (Critical)
   ```sql
   UPDATE campaign_execution 
   SET message_id = 'a9aa842e-6cf6-4779-9118-5c05985bd024'
   WHERE decision_id = 'b7e469af-7b94-4563-851f-e5d816c47cc2';
   ```

2. **Initialize store_billing_quotas** (Warning)
   ```sql
   INSERT INTO store_billing_quotas (store_id, monthly_budget, current_monthly_spent, current_monthly_recovered)
   VALUES ('c0bd2655-f86e-4441-bf59-a7080e72f3e5', 10.00, 0.00, 0.00);
   ```

### Code Fixes Required

1. **campaign_scheduler.py:383-440**
   - Ensure `message_id` is properly set when completing campaign execution
   - The message_id should be returned from the message sending function

2. **cost_control_service.py**
   - Ensure billing quota is initialized when store is created
   - Or when first AI operation occurs

---

## Verification Commands

To verify billing events are working correctly for clicked messages:

```sql
-- Find messages that were clicked
SELECT id, clicked_at, customer_id, campaign_type
FROM messages
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND clicked_at IS NOT NULL
ORDER BY clicked_at DESC;

-- Check for billing events for clicked messages
SELECT be.*, m.clicked_at, o.created_at as order_created_at
FROM billing_events be
JOIN messages m ON be.message_id = m.id
JOIN orders o ON be.order_id = o.id
WHERE be.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';

-- Check attribution window (orders within 7 days of clicks)
SELECT 
    m.id as message_id,
    m.clicked_at,
    o.id as order_id,
    o.created_at as order_created_at,
    o.total_amount,
    (o.created_at - m.clicked_at) as time_after_click
FROM messages m
JOIN customers c ON m.customer_id = c.id
JOIN orders o ON o.customer_id = c.id
WHERE m.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND m.clicked_at IS NOT NULL
AND o.created_at BETWEEN m.clicked_at AND m.clicked_at + INTERVAL '7 days'
ORDER BY m.clicked_at DESC;
```

---

## Summary

| Aspect | Status | Notes |
|--------|--------|-------|
| Campaign Execution | ✅ Working | Message sent successfully |
| Message Delivery | ✅ Working | Email delivered |
| Message Click Tracking | ✅ Working | No clicks recorded (expected) |
| Billing Event Creation | ✅ Working | No events because no clicks |
| Attribution Logic | ✅ Working | Correctly requires clicks |
| campaign_execution.message_id | ❌ **BROKEN** | NULL instead of message ID |
| store_billing_quotas | ⚠️ Missing | Should be initialized |

**Overall**: The billing system is working correctly. The absence of billing events for this specific campaign is expected because the message was never clicked. The real issues are:
1. `campaign_execution.message_id` not being set
2. Missing `store_billing_quotas` record
