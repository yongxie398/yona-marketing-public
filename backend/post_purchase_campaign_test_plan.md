# Post-Purchase Campaign Test Plan
## Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5 (yona-prod)

---

## 1. Store Snapshot (Before Test)

### Store Info
| Field | Value |
|-------|-------|
| id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| name | yona-prod |
| domain | yona-prod.myshopify.com |
| platform_store_id | 99472933152 |
| status | active |
| paused | false |
| brand_tone | friendly |
| frequency_caps | {"daily": 50, "weekly": 1000} |
| timezone | America/New_York |
| onboarding_step | ai_live |

### Existing Customers (Top 5)
| id | external_customer_id | email | first_name | last_name | email_opt_in | sms_opt_in |
|----|---------------------|-------|-----------|-----------|-------------|-----------|
| 192f808e-14f8-457b-adfd-f3e5a4752c67 | test_complete_123 | changed@example.com | Changed | Payload | false | false |
| fca4330b-c95f-40d1-862c-4be8f6e02ac8 | test_1775448119.176568 | test_return@example.com | Updated | Return | true | true |
| 68a2c1ec-933c-49e4-8b86-11ac1ff66074 | test_1775399486.965232 | test_return@example.com | Updated | Return | true | true |
| f1d188a3-2f91-4dc3-af68-977645d9c51a | test_1775440345.687418 | test_return@example.com | Updated | Return | true | true |
| 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | 10230848192800 | yongxie398@gmail.com | steven | xie | true | false |

### Existing Orders (Top 5)
| id | customer_id | external_order_id | total_amount | currency | ordered_at |
|----|------------|-------------------|-------------|----------|-----------|
| 8278ce11-3dc3-476d-a4e2-b75010d1e971 | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | test_order_20260414_162941_951650b5 | 500.00 | USD | 2026-04-14T08:29:41.867Z |
| 443a22ef-2bcb-4b89-aa4b-8e01b038eeb1 | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | test_order_20260414_162804_966e4132 | 500.00 | USD | 2026-04-14T08:28:04.443Z |
| 31397318-4f93-4680-89b2-83eb32068d9b | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | 6986375495968 | 600.00 | USD | 2026-04-14T07:32:12.000Z |
| 67ce79bd-2825-4e8a-a08d-68126b2f64b3 | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | 6986333847840 | 749.95 | USD | 2026-04-14T06:58:56.000Z |
| d3c188f5-d1b5-489a-a5f4-fde695318885 | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | 6986298884384 | 600.00 | USD | 2026-04-14T06:31:46.000Z |

### Existing Campaign Executions (Top 5)
| id | campaign_type | status | scheduled_at | executed_at | completed_at | error_message |
|----|--------------|--------|-------------|------------|-------------|--------------|
| df45eed0-0f19-4034-9152-c355c9857678 | post_purchase | completed | 2026-04-14T07:33:20.365Z | 2026-04-14T07:33:31.828Z | 2026-04-14T07:33:43.902Z | null |
| 2c55428b-441c-40c5-8ba0-947624a5b5b2 | checkout_abandonment | cancelled | 2026-04-14T08:32:08.541Z | null | null | Superseded by purchase_completed event |
| 480c0587-e39d-4026-9f92-4a29a792f211 | browse_abandonment | cancelled | 2026-04-14T11:32:02.513Z | null | null | Superseded by checkout_started event |
| 389751bd-fbeb-4792-b13a-e6c541b67459 | post_purchase | completed | 2026-04-14T07:00:04.648Z | 2026-04-14T07:00:11.854Z | 2026-04-14T07:00:30.098Z | null |
| c0b751c7-e2e8-414b-9d34-2403316bceb4 | checkout_abandonment | cancelled | 2026-04-14T07:58:48.721Z | null | null | Superseded by purchase_completed event |

### Customer Journey State
| store_id | customer_id | current_state | previous_state | transition_reason | entered_at |
|----------|------------|--------------|---------------|------------------|-----------|
| c0bd2655-f86e-4441-bf59-a7080e72f3e5 | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | purchased | checkout_active | purchase_completed | 2026-04-14T07:32:18.760Z |

---

## 2. Complete Post-Purchase Campaign Flow

### Trigger Event
- **Event Type**: `checkout_started` (Shopify webhook: `checkouts/create`) OR `purchase_completed` (Shopify webhook: `orders/create`)
- For post-purchase campaign, the flow starts with `purchase_completed` event.

### Flow Diagram
```
Shopify Webhook (orders/create)
    |
    v
EventProcessor.process_event()
    |
    +---> 1. Check store pause status (stores.paused)
    |       READ: stores.paused WHERE id = store_id
    |
    +---> 2. Validate event data
    |
    +---> 3. Check duplicate events
    |       READ: events WHERE store_id = ? AND payload->>'id' = external_event_id
    |
    +---> 4. Normalize event
    |       Maps "orders/create" -> "purchase_completed"
    |
    +---> 5. Ensure customer exists
    |       READ: customers WHERE store_id = ? AND external_customer_id = ?
    |       IF NOT EXISTS:
    |           INSERT: customers (store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at)
    |       ELSE IF data changed:
    |           UPDATE: customers SET email=?, first_name=?, last_name=?, phone=?, email_opt_in=?, sms_opt_in=?, updated_at=NOW()
    |
    +---> 6. Store event
    |       INSERT: events (store_id, customer_id, event_type, occurred_at, payload, created_at)
    |
    +---> 7. Process customer journey state transition
    |       READ: customer_journey_state WHERE customer_id = ? AND store_id = ?
    |       IF EXISTS:
    |           UPDATE: customer_journey_state SET current_state='purchased', previous_state=?, transition_reason='purchase_completed', entered_at=NOW(), updated_at=NOW()
    |       ELSE:
    |           INSERT: customer_journey_state (store_id, customer_id, current_state, previous_state, transition_reason, entered_at, updated_at)
    |
    +---> 8. Record customer activity
    |       (Calls ActivityFeedService - may update customers.last_activity_at, customers.last_order_at)
    |
    +---> 9. Create order from webhook (for purchase_completed)
    |       READ: orders WHERE store_id = ? AND external_order_id = ?
    |       IF NOT EXISTS:
    |           INSERT: orders (store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at)
    |
    +---> 10. Trigger attribution for order
    |        (Calls AttributionService - may create/update revenue_attributions, billing_events)
    |
    +---> 11. Handle campaign superseding
    |        UPDATE: campaign_execution SET status='cancelled', error_message='Superseded by purchase_completed event', updated_at=NOW()
    |        WHERE customer_id = ? AND store_id = ? AND campaign_type IN ('cart_abandonment', 'checkout_abandonment', 'browse_abandonment') AND status = 'pending'
    |
    +---> 12. Trigger decision engine
             AIDecisionEngine.process_event()
                 |
                 +---> _build_context_from_event()
                 |       READ: stores (name, domain, status, paused, frequency_caps, access_token)
                 |       READ: customers (id, email, first_name, last_name, email_opt_in)
                 |       READ: events (recent events for behavioral data)
                 |       READ: messages (opens_7d, clicks_7d for email engagement)
                 |       READ: messages (count 24h, count 7d for fatigue)
                 |
                 +---> make_decision()
                         |
                         +---> _determine_campaign_type()
                         |       Returns: CampaignType.POST_PURCHASE for purchase_completed
                         |
                         +---> Control group check (10% holdout)
                         |
                         +---> _check_higher_priority_pending()
                         |       READ: campaign_execution WHERE customer_id = ? AND store_id = ? AND status = 'pending'
                         |
                         +---> _check_fatigue_limits()
                         |       Uses fatigue data from context
                         |
                         +---> _apply_business_rules()
                         |       Rule 1: email_opt_in must be true
                         |
                         +---> _create_send_decision()
                                 Returns decision dict with campaign_type='post_purchase'
                 |
                 +---> CampaignScheduler.schedule_campaign()
                         |
                         +---> Calculate delay (default 7 days for post_purchase)
                         |
                         +---> Store AI context
                         |       INSERT: ai_contexts (store_id, customer_id, trigger_event_id, context_payload, created_at)
                         |
                         +---> Create AI decision
                         |       INSERT: ai_decisions (context_id, store_id, decision_type, campaign_type, channel, scheduled_at, decision_reason, created_at)
                         |
                         +---> Create campaign execution
                                 INSERT: campaign_execution (decision_id, store_id, customer_id, campaign_type, status, scheduled_at, context_id, created_at)
```

---

## 3. Expected Database Operations (Column-Level)

### For `purchase_completed` Event Flow:

#### Table: `events`
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| INSERT | id | auto-generated UUID |
| | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | customer_id | resolved internal customer UUID |
| | event_type | 'purchase_completed' |
| | occurred_at | event timestamp |
| | payload | full Shopify order JSON |
| | created_at | NOW() |
| | external_event_id | Shopify event ID (if available) |

#### Table: `customers`
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| READ | id, store_id, external_customer_id, email, first_name, last_name, email_opt_in, sms_opt_in | lookup by store_id + external_customer_id |
| INSERT (if new) | id | auto-generated UUID |
| | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | external_customer_id | Shopify customer ID |
| | email, first_name, last_name, phone | from payload |
| | email_opt_in, sms_opt_in | from payload marketing consent |
| | created_at, updated_at | NOW() |
| UPDATE (if changed) | email, first_name, last_name, phone, email_opt_in, sms_opt_in | updated fields |
| | updated_at | NOW() |

#### Table: `orders`
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| READ | id, store_id, external_order_id | check for duplicate |
| INSERT | id | auto-generated UUID |
| | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | customer_id | resolved internal customer UUID |
| | external_order_id | Shopify order ID |
| | total_amount | order total_price |
| | currency | order currency |
| | ordered_at | order created_at |
| | created_at | NOW() |

#### Table: `customer_journey_state`
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| READ | current_state, previous_state, transition_reason, entered_at, updated_at | lookup by store_id + customer_id |
| INSERT/UPDATE | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | customer_id | internal customer UUID |
| | current_state | 'purchased' |
| | previous_state | previous state (e.g., 'checkout_active') |
| | transition_reason | 'purchase_completed' |
| | entered_at | NOW() |
| | updated_at | NOW() |

#### Table: `campaign_execution` (Superseding)
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| READ | id, campaign_type, status | find pending campaigns for customer+store |
| UPDATE | status | 'cancelled' |
| | error_message | 'Superseded by purchase_completed event' |
| | updated_at | NOW() |

#### Table: `ai_contexts`
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| INSERT | id | auto-generated UUID |
| | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | customer_id | internal customer UUID |
| | trigger_event_id | events.id (the purchase_completed event) |
| | context_payload | JSON with store, customer, decision, trigger_event |
| | created_at | NOW() |

#### Table: `ai_decisions`
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| INSERT | id | auto-generated UUID |
| | context_id | ai_contexts.id |
| | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | decision_type | 'send' |
| | campaign_type | 'post_purchase' |
| | channel | 'email' |
| | scheduled_at | NOW() + 7 days (default post-purchase delay) |
| | decision_reason | 'Scheduled post_purchase campaign with X minute delay' |
| | created_at | NOW() |

#### Table: `campaign_execution` (New Campaign)
| Operation | Columns | Expected Values |
|-----------|---------|-----------------|
| INSERT | id | auto-generated UUID |
| | decision_id | ai_decisions.id |
| | store_id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| | customer_id | internal customer UUID |
| | campaign_type | 'post_purchase' |
| | status | 'pending' |
| | scheduled_at | NOW() + 7 days |
| | context_id | ai_contexts.id |
| | created_at | NOW() |
| | updated_at | NOW() |

---

## 4. Pre-Test Queries (Run Before Triggering Event)

Run these queries to capture the baseline state:

```sql
-- 1. Store status
SELECT id, name, status, paused, frequency_caps, brand_tone FROM stores WHERE id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';

-- 2. Customer count
SELECT COUNT(*) as customer_count FROM customers WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';

-- 3. Recent events count
SELECT event_type, COUNT(*) as count FROM events WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' AND created_at > NOW() - INTERVAL '1 hour' GROUP BY event_type;

-- 4. Pending campaigns
SELECT campaign_type, status, COUNT(*) as count FROM campaign_execution WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' AND status = 'pending' GROUP BY campaign_type, status;

-- 5. Recent orders
SELECT COUNT(*) as order_count FROM orders WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' AND created_at > NOW() - INTERVAL '1 hour';

-- 6. Customer journey states
SELECT customer_id, current_state, transition_reason, updated_at FROM customer_journey_state WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

---

## 5. Post-Event Verification Queries (Run After Triggering Event)

Run these queries immediately after triggering the checkout/create event:

```sql
-- 1. Verify new event created
SELECT id, event_type, customer_id, occurred_at, created_at FROM events WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY created_at DESC LIMIT 5;

-- 2. Verify customer record (created or updated)
SELECT id, external_customer_id, email, first_name, last_name, email_opt_in, sms_opt_in, updated_at FROM customers WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY updated_at DESC LIMIT 5;

-- 3. Verify order created
SELECT id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at FROM orders WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY created_at DESC LIMIT 5;

-- 4. Verify customer journey state updated
SELECT customer_id, current_state, previous_state, transition_reason, entered_at, updated_at FROM customer_journey_state WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY updated_at DESC;

-- 5. Verify campaigns superseded (if any pending abandonment campaigns existed)
SELECT id, campaign_type, status, error_message, updated_at FROM campaign_execution WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY updated_at DESC LIMIT 10;

-- 6. Verify AI context created
SELECT id, store_id, customer_id, trigger_event_id, created_at FROM ai_contexts WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY created_at DESC LIMIT 5;

-- 7. Verify AI decision created
SELECT id, context_id, store_id, decision_type, campaign_type, scheduled_at, decision_reason, created_at FROM ai_decisions WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY created_at DESC LIMIT 5;

-- 8. Verify campaign execution created
SELECT id, decision_id, store_id, customer_id, campaign_type, status, scheduled_at, context_id, created_at FROM campaign_execution WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' ORDER BY created_at DESC LIMIT 5;

-- 9. Verify no duplicate events
SELECT payload->>'id' as external_event_id, COUNT(*) as count FROM events WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' GROUP BY payload->>'id' HAVING COUNT(*) > 1;
```

---

## 6. Expected Outcomes Checklist

After triggering a `checkout/create` event (which maps to `checkout_started`), then completing purchase with `orders/create` (which maps to `purchase_completed`):

### For checkout_started event:
- [ ] New record in `events` table with event_type = 'checkout_started'
- [ ] Customer record created/updated in `customers` table
- [ ] Customer journey state updated to 'checkout_active' (if transition applies)
- [ ] If customer has email_opt_in = true and passes all business rules:
  - [ ] AI context record created in `ai_contexts`
  - [ ] AI decision record created in `ai_decisions` with campaign_type = 'checkout_abandonment'
  - [ ] Campaign execution record created in `campaign_execution` with status = 'pending', scheduled_at = NOW() + 1 hour
- [ ] Any existing lower-priority pending campaigns (browse_abandonment) are superseded/cancelled

### For orders/create (purchase_completed) event:
- [ ] New record in `events` table with event_type = 'purchase_completed'
- [ ] Customer record updated in `customers` table (if data changed)
- [ ] Order record created in `orders` table
- [ ] Customer journey state updated to 'purchased'
- [ ] Any pending abandonment campaigns (cart_abandonment, checkout_abandonment, browse_abandonment) are superseded/cancelled
- [ ] If customer has email_opt_in = true and passes all business rules:
  - [ ] AI context record created in `ai_contexts`
  - [ ] AI decision record created in `ai_decisions` with campaign_type = 'post_purchase'
  - [ ] Campaign execution record created in `campaign_execution` with status = 'pending', scheduled_at = NOW() + 7 days

### Negative Cases to Watch:
- [ ] If store.paused = true, event should be skipped (no DB writes except maybe logs)
- [ ] If customer.email_opt_in = false, no campaign should be scheduled
- [ ] If duplicate event (same external_event_id), should be skipped
- [ ] If customer in control group (10%), decision should be SKIP

---

## 7. Test Execution Steps

1. **Capture Baseline**: Run all "Pre-Test Queries" and save results
2. **Trigger Event**: Send a `checkout/create` webhook to the store
3. **Wait for Processing**: Allow 5-10 seconds for async processing
4. **Capture Results**: Run all "Post-Event Verification Queries"
5. **Trigger Purchase**: Send an `orders/create` webhook for the same checkout
6. **Wait for Processing**: Allow 5-10 seconds for async processing
7. **Capture Results**: Run all "Post-Event Verification Queries" again
8. **Compare**: Check actual results against expected outcomes in this plan
