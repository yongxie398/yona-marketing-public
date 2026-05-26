# Plan: purchase_completed Event Flow Analysis & Inspection

## Store Baseline Snapshot
**Store ID:** `c0bd2655-f86e-4441-bf59-a7080e72f3e5` (yona-prod)
**Status:** active, not paused, has access_token
**Customer:** `0c0aaf31-57ac-4e71-bca8-05820a31ec1c` (steven xie, yongxie398@gmail.com)
**Customer State:** `re_engaged` (transitioned from checkout_active via email_clicked)
**Email Preferences:** post_purchase=true, all_marketing=false, marketing=false, unsubscribed_at=2026-04-27
**Current Pending Campaigns:** 1 checkout_abandonment (scheduled_at=2026-04-29 09:00 UTC)

**Subscription:** Starter plan, active, 8% revenue share, first_month_free=true, free_tier=$200
**Billing Period:** 2026-04-26 → 2026-05-26, first_month_free_active=true
**Billing Summary:** total_recovered=$3,874.85, free_tier_remaining=$0, billable_revenue=$0, calculated_fee=$0
**Recent Billing Events:** 4 events with billing_status="first_month_free" (no fees charged), 6 events with "billed"/"charged" status from prior Growth plan period
**Revenue Attributions:** 10 records, all using "last_ai_touch" model, attributed to 2 messages (494862e6 and 7868f421)

---

## Phase 1: Complete Flow Analysis (Column-Level DB Operations)

### Step 1: Store Pause Check
**Service:** EventProcessor.process_event() [L64-74]
**DB Op:** SELECT on `stores`
```
Columns read: id, paused, status
Condition: id = :store_id
```
- If `paused = true` → skip processing entirely

### Step 2: Event Validation & Duplicate Check
**Service:** EventProcessor.process_event() [L76-92]
**DB Op:** SELECT on `events`
```
Columns read: id
Condition: store_id = :store_id AND payload->>'id' = :external_event_id
```
- If duplicate found → skip processing

### Step 3: Event Normalization
**Service:** EventProcessor._normalize_event() [L94-98]
- Maps Shopify `orders/create` → `purchase_completed`
- No DB operations

### Step 4: Customer Resolution
**Service:** EventProcessor.process_event() [L121-237]

**4a. If customer_id exists in payload:**
**DB Op:** SELECT on `customers`
```
Columns read: id, store_id, external_customer_id, email, first_name, last_name, email_opt_in, sms_opt_in, created_at
Condition: store_id = :store_id AND external_customer_id = :external_customer_id
```
- If not found → INSERT into `customers` (via _ensure_customer_exists)
- If found → UPDATE `customers` with payload data

**4b. If no customer_id but guest_checkout_info:**
**DB Op:** SELECT on `customers`
```
Columns read: id
Condition: store_id = :store_id AND email = :email
```
- If found → use existing customer_id
- If not found → INSERT into `customers`:
```
Columns written: store_id, external_customer_id (guest_ prefix), email, first_name, last_name
```

**4c. Fallback for purchase_completed (no customer_id, no guest info):**
**DB Op:** SELECT on `customers`
```
Columns read: id
Condition: store_id = :store_id AND email = :order_email
```
- Tries: payload.email → customer.email → shipping_address.email → billing_address.email

### Step 5: Store Event Record
**Service:** EventProcessor.process_event() [L252-263]
**DB Op:** INSERT into `events`
```
Columns written: id (gen_random_uuid), store_id, customer_id, event_type, occurred_at, payload (jsonb), created_at (NOW())
```

### Step 6: Customer Journey State Transition
**Service:** CustomerStateManager.process_event_transition() [L266-287]

**6a. Read current state:**
**DB Op:** SELECT on `customer_journey_state`
```
Columns read: customer_id, store_id, current_state, previous_state, transition_reason, entered_at, updated_at
Condition: customer_id = :customer_id AND store_id = :store_id
```

**6b. Determine next state:**
- `purchase_completed` → transitions to `PURCHASED` from any state (BROWSING, CART_ACTIVE, CHECKOUT_ACTIVE, PURCHASED)

**6c. Clear sessions:**
**DB Op:** DELETE/UPDATE on `product_view_sessions` (via product_view_tracker.clear_session)
- When transitioning to PURCHASED: only logs (superseding handles cancellation)

**6d. Write new state:**
**DB Op:** UPSERT on `customer_journey_state`
```
Columns written: customer_id, store_id, current_state='purchased', previous_state=<old>, transition_reason='purchase_completed', entered_at=NOW(), updated_at=NOW()
```

### Step 7: Activity Feed Recording
**Service:** ActivityFeedService.record_customer_activity() [L303-329]

**7a. Verify customer exists:**
**DB Op:** SELECT on `customers`
```
Columns read: id
Condition: id = :customer_id
```

**7b. Update activity timestamps:**
**DB Op:** UPDATE on `customers`
```
Columns written: last_activity_at = NOW(), updated_at = NOW()
Condition: id = :customer_id
```

**7c. Update order timestamp (purchase_completed specific):**
**DB Op:** UPDATE on `customers`
```
Columns written: last_order_at = NOW()
Condition: id = :customer_id
```

### Step 8: Order Creation
**Service:** EventProcessor._create_order_from_webhook() [L331-342, 528-610]

**8a. Check for duplicate order:**
**DB Op:** SELECT on `orders`
```
Columns read: id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at
Condition: store_id = :store_id AND external_order_id = :order_id
```

**8b. Create order record:**
**DB Op:** INSERT into `orders`
```
Columns written: id (gen_random_uuid), store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at (NOW())
```

### Step 9: Attribution
**Service:** AttributionService.attribute_order_to_message() [L992-1004]

**9a. Get order details:**
**DB Op:** SELECT on `orders` JOIN `customers`
```
Columns read: o.id, o.customer_id, o.total_amount, o.ordered_at, c.id, c.email
Condition: o.external_order_id = :order_id AND o.store_id = :store_id
```

**9b. Find last clicked message (7-day window):**
**DB Op:** SELECT on `messages` LEFT JOIN `ai_decisions`
```
Columns read: m.id, m.sent_at, m.clicked_at, m.decision_id, d.decision_type, d.campaign_type
Condition: m.customer_id = :customer_id AND m.store_id = :store_id AND m.clicked_at IS NOT NULL AND m.clicked_at < :ordered_at AND m.clicked_at >= :window_start AND m.status = 'clicked'
ORDER BY m.clicked_at DESC LIMIT 1
```

**9c. Get store subscription for billing:**
**DB Op:** SELECT on `stores` LEFT JOIN `subscriptions` LEFT JOIN `plans`
```
Columns read: s.tenant_id, sub.id, sub.plan_id, p.slug, p.revenue_share_percentage, p.price_monthly, p.first_month_free, sub.current_period_start, sub.current_period_end, sub.original_subscription_started_at, sub.shopify_line_item_id
```

**9d. Check existing billing event:**
**DB Op:** SELECT on `billing_events`
```
Columns read: 1
Condition: order_id = :order_id
```

**9e. Create billing event (if attribution found):**
**DB Op:** INSERT into `billing_events`
```
Columns written: tenant_id, store_id, order_id, message_id, revenue_amount, fee_percentage, calculated_fee, billing_status, ...
```

**9f. Call Shopify API for usage charge (if billing_status = 'pending')**

### Step 10: Campaign Superseding
**Service:** CampaignSupersedeService.handle_event_superseding() [L344-350]

**10a. Determine campaigns to cancel:**
- `purchase_completed` cancels: `cart_abandonment`, `checkout_abandonment`, `browse_abandonment`
- Does NOT cancel: `post_purchase` (same priority, independent lifecycle)

**10b. Cancel pending campaigns:**
**DB Op:** UPDATE on `campaign_execution`
```
Columns written: status = 'cancelled', error_message = 'Superseded by purchase_completed event', updated_at = NOW()
Condition: customer_id = :customer_id AND store_id = :store_id AND campaign_type IN ('cart_abandonment', 'checkout_abandonment', 'browse_abandonment') AND status = 'pending'
RETURNING: id, decision_id
```

**10c. Update associated decisions:**
**DB Op:** UPDATE on `ai_decisions`
```
Columns written: message_status = 'cancelled'
Condition: id IN (<cancelled_decision_ids>) AND message_status IS NULL
```

### Step 11: AI Decision Engine Trigger
**Service:** EventProcessor._trigger_decision_engine() [L352-358, 859-990]

**11a. Fetch customer data:**
**DB Op:** SELECT on `customers`
```
Columns read: id, store_id, external_customer_id, email, first_name, last_name, phone, email_opt_in, sms_opt_in, created_at, updated_at, redacted_at
Condition: id = :customer_id
```

**11b. Fetch store data:**
**DB Op:** SELECT on `stores`
```
Columns read: id, domain, access_token, name, brand_tone, tenant_id, platform_store_id, status, paused, frequency_caps
Condition: id = :store_id
```

**11c. Decision Engine - Determine campaign type:**
- `purchase_completed` → `CampaignType.POST_PURCHASE`

**11d. Control group check:**
- 10% holdout for A/B testing (hash-based, no DB read)

**11e. Check higher priority pending campaigns:**
**DB Op:** SELECT on `campaign_execution`
```
Columns read: campaign_type, status
Condition: customer_id = :customer_id AND store_id = :store_id AND status IN ('pending', 'processing')
```

**11f. Check fatigue limits:**
**DB Op:** SELECT on `messages`
```
Columns read: COUNT(*) for 24h and 7d windows
Condition: customer_id = :customer_id AND store_id = :store_id AND sent_at >= :window_start
```

**11g. Business rules check:**
- Rule 0: Email preference `post_purchase` must be True
  **DB Op:** SELECT on `email_preferences`
  ```
  Columns read: cart_abandonment, browse_abandonment, post_purchase, repeat_purchase, marketing, all_marketing
  Condition: customer_id = :customer_id AND store_id = :store_id
  ```
- Rule 1: `customers.email_opt_in` must be True
- Rules 2-5: Not applicable for post_purchase

**11h. If all checks pass → create send decision**

### Step 12: Campaign Scheduling
**Service:** CampaignScheduler.schedule_campaign() [L537-707]

**12a. Duplicate check:**
**DB Op:** SELECT on `campaign_execution`
```
Columns read: id
Condition: store_id = :store_id AND customer_id = :customer_id AND campaign_type = 'post_purchase' AND status IN ('pending', 'processing')
```
- If found → skip (return None)

**12b. Calculate scheduled_at:**
- Default: NOW() + 7 days (POST_PURCHASE_DELAY_DAYS=7)
- Can be overridden by AI optimal time or custom_delay_minutes

**12c. Store context:**
**DB Op:** INSERT into `ai_contexts`
```
Columns written: id (gen_random_uuid), store_id, customer_id, trigger_event_id, context_payload (jsonb), created_at (NOW())
```

**12d. Create decision + execution records (single transaction):**
**DB Op:** INSERT into `ai_decisions`
```
Columns written: id (gen_random_uuid), context_id, store_id, customer_id, customer_email, customer_name, decision_type='send', campaign_type='post_purchase', channel='email', scheduled_at, decision_reason, created_at (NOW())
```

**DB Op:** INSERT into `campaign_execution`
```
Columns written: id (gen_random_uuid), decision_id, store_id, customer_id, campaign_type='post_purchase', status='pending', scheduled_at, context_id, created_at (NOW())
```

---

## Phase 1.5: Billing Tables Deep Analysis (Column-Level)

The `purchase_completed` event triggers the Attribution Service which touches **6 billing-related tables**. Here's the column-level breakdown:

### Billing Table 1: `subscriptions` (READ)
**DB Op:** SELECT on `subscriptions` JOIN `plans`
```
Columns read: s.tenant_id, sub.id, sub.plan_id, sub.status, sub.current_period_start, sub.current_period_end, sub.original_subscription_started_at, sub.shopify_line_item_id, sub.pause_start, sub.pause_end, p.slug, p.revenue_share_percentage, p.price_monthly, p.first_month_free
Condition: s.id = :store_id AND sub.status = 'active' AND (sub.pause_start IS NULL OR (sub.pause_end IS NOT NULL AND sub.pause_end <= NOW()))
```
**Current values for this store:**
- subscription_id: fd8efe0a-3564-4112-9f01-da7331c91aee
- plan: Starter (slug=starter), 8% revenue share, first_month_free=true
- current_period: 2026-04-26 → 2026-05-26
- original_subscription_started_at: 2026-04-11 (18 days ago → still within first month free!)
- shopify_line_item_id: gid://shopify/AppSubscriptionLineItem/36000203040?v=1&index=0

### Billing Table 2: `billing_events` (READ then INSERT)
**DB Op 1:** SELECT duplicate check
```
Columns read: 1
Condition: order_id = :order_id
```

**DB Op 2:** INSERT into `billing_events`
```
Columns written: id (gen_random_uuid), tenant_id, store_id, order_id, message_id, invoice_id, revenue_amount, fee_percentage, calculated_fee, free_tier_used, billable_revenue, plan_type, plan_id, attribution_window_days, billing_status, billed_at, ordered_at, created_at (NOW())
```

**Billing status flow for this store (first_month_free is active):**
1. If attribution found → `billing_status = 'first_month_free'`, `calculated_fee = 0.00`, `billed_at = NOW()`
2. If no attribution → no billing_event created at all

### Billing Table 3: `invoices` (INSERT, conditional)
**DB Op:** INSERT into `invoices` (only if billing_status in ['pending', 'first_month_free'])
```
Columns written: id (gen_random_uuid), store_id, subscription_id, number (INV-{store_short}-{date}-{seq}), status ('paid' for first_month_free, 'pending' for normal), amount, currency='USD', description, order_reference, recovered_amount, fee_percentage, shopify_billing_period_end, created_at (NOW()), updated_at (NOW())
```

**Then UPDATE billing_events:**
```
Columns written: invoice_id = <new_invoice_id>
Condition: id = :billing_event_id
```

### Billing Table 4: `ai_decisions` (UPDATE, conditional)
**DB Op:** UPDATE on `ai_decisions`
```
Columns written: revenue_amount = :revenue_amount
Condition: id = :decision_id
```
- Only updated if the attributed message has an associated decision_id

### Billing Table 5: `revenue_attributions` (READ then INSERT)
**DB Op 1:** SELECT duplicate check
```
Columns read: 1
Condition: order_id = :order_id
```

**DB Op 2:** INSERT into `revenue_attributions`
```
Columns written: id (gen_random_uuid), order_id, message_id, attributed_amount, attribution_model='last_ai_touch', attributed_at (NOW())
```
**Note:** The INSERT in attribution_service.py does NOT write `store_id`, `customer_id`, `campaign_id`, or `attribution_window_days` — these columns exist in the table but are not populated by the current code.

### Billing Table 6: `store_billing_summaries` (UPDATE, conditional)
**DB Op:** UPDATE on `store_billing_summaries` (only if billing_status in ['billed', 'charged', 'first_month_free', 'no_fee'])
```
Columns written: total_recovered_revenue += revenue_amount, free_tier_remaining -= free_tier_used, billable_revenue += billable_revenue, calculated_fee += calculated_fee, ai_messages_sent += 1, emails_sent += 1, updated_at = NOW()
Condition: store_id = :store_id AND billing_period_start <= NOW() AND billing_period_end > NOW()
```

### Shopify API Call (External)
If `should_charge_shopify = true` AND `calculated_fee > 0`:
- Calls `ShopifyBillingService.create_app_usage_record()` with store_id, description, price, reference
- On success: UPDATE `billing_events.billing_status = 'billed'`, `shopify_usage_charge_id = <id>`
- On success: UPDATE `invoices.status = 'paid'`, `shopify_usage_charge_id = <id>`
- On failure: UPDATE `billing_events.billing_status = 'failed'`, `invoices.status = 'failed'`

**For this store specifically:** Since `first_month_free_active = true` and the subscription started 2026-04-11 (18 days ago, within 30-day window), all new attributions will have `billing_status = 'first_month_free'` with `calculated_fee = 0.00`. No Shopify API charge will be made.

---

## Phase 2: Post-Trigger Inspection Plan

After you trigger the `purchase_completed` event, I will execute these checks:

### Check 1: Event Record
```sql
SELECT id, store_id, customer_id, event_type, occurred_at, created_at
FROM events
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND event_type = 'purchase_completed'
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** New event record with event_type='purchase_completed', customer_id populated

### Check 2: Customer State Transition
```sql
SELECT customer_id, store_id, current_state, previous_state, transition_reason, entered_at, updated_at
FROM customer_journey_state
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```
**Expected:** current_state='purchased', transition_reason='purchase_completed'

### Check 3: Customer Activity Timestamps
```sql
SELECT id, last_activity_at, last_order_at, updated_at
FROM customers
WHERE id = '0c0aaf31-57ac-4e71-bca8-05820a31ec1c';
```
**Expected:** last_activity_at and last_order_at updated to NOW()

### Check 4: Order Record
```sql
SELECT id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at, created_at
FROM orders
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC LIMIT 3;
```
**Expected:** New order record with matching external_order_id and total_amount

### Check 5: Campaign Superseding
```sql
SELECT id, decision_id, campaign_type, status, error_message, updated_at
FROM campaign_execution
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND status = 'cancelled'
ORDER BY updated_at DESC LIMIT 5;
```
**Expected:** Any previously pending cart/checkout/browse abandonment campaigns now cancelled with "Superseded by purchase_completed event"

### Check 6: AI Decision Record
```sql
SELECT id, store_id, customer_id, decision_type, campaign_type, scheduled_at, decision_reason, message_status, created_at
FROM ai_decisions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND campaign_type = 'post_purchase'
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** New ai_decisions record with campaign_type='post_purchase', decision_type='send'

### Check 7: Campaign Execution Record
```sql
SELECT id, decision_id, store_id, customer_id, campaign_type, status, scheduled_at, context_id, created_at
FROM campaign_execution
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND campaign_type = 'post_purchase'
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** New campaign_execution record with status='pending', scheduled_at = ~7 days from now

### Check 8: AI Context Record
```sql
SELECT id, store_id, customer_id, trigger_event_id, context_payload IS NOT NULL as has_payload, created_at
FROM ai_contexts
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC LIMIT 3;
```
**Expected:** New ai_contexts record with trigger_event_id pointing to the purchase_completed event

### Check 9: Attribution Result
```sql
SELECT id, store_id, customer_id, order_id, message_id, decision_id, attributed_amount, attribution_method, billing_status, created_at
FROM revenue_attributions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** Attribution record IF there was a clicked email within 7 days before the order

### Check 10: Billing Event
```sql
SELECT id, store_id, order_id, revenue_amount, fee_percentage, calculated_fee, billing_status, created_at
FROM billing_events
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** Billing event IF attribution was successful

---

## Phase 3: Known Issues & Gaps to Watch For

### GAP-1: Customer Resolution Race Condition
- `_ensure_customer_exists` and `_create_order_from_webhook` both try to resolve/create the customer
- The order creation step (Step 8) re-resolves the customer independently, potentially creating a duplicate or using a different customer_id than the event's `final_customer_id`

### ~~GAP-2: last_activity_at / last_order_at Staleness~~ — DISMISSED
- Manually modified for testing re_engagement condition; not a real issue

### ~~GAP-3: Email Preference all_marketing=false~~ — DISMISSED
- `all_marketing` is NOT a master unsubscribe — it's a computed flag indicating whether all individual campaign preferences are subscribed
- The individual preference `post_purchase=true` is the authoritative check, which is correct

### GAP-4: Pending checkout_abandonment Campaign
- There's currently a pending `checkout_abandonment` campaign (id=0b290564, scheduled_at=2026-04-29 09:00 UTC)
- The `purchase_completed` superseding should cancel this
- **Watch:** Verify this campaign gets cancelled with the correct error_message

### GAP-5: Attribution Only Checks Clicked Emails
- Attribution only finds messages with `clicked_at IS NOT NULL` and `status = 'clicked'`
- If a customer opened but didn't click an email, no attribution is created
- This is by design (last-touch click attribution)

### GAP-6: No Duplicate Order Protection in _create_order_from_webhook
- The method checks `get_order_by_external_id` but uses the raw `order_id` from payload
- If the Shopify order ID format differs between event payload and what's stored, duplicates could occur
- **Watch:** Verify no duplicate order records after trigger

### GAP-7: Campaign Scheduler Delay Configuration
- Post-purchase default delay is 7 days
- The store's `campaign_delay_settings` column could override this
- **Watch:** Check the actual scheduled_at in campaign_execution vs expected delay

### GAP-8: customer_journey_state TTL
- The PURCHASED state has a 30-day TTL
- If the state expires before the post_purchase email is sent (7 days), the state will reset to BROWSING
- The campaign scheduler re-checks preferences but does NOT re-check journey state before sending
- **Watch:** Whether the journey state is still 'purchased' when the post_purchase email actually sends

### GAP-9: Redaction Guard Check Timing
- Redaction is checked in both _trigger_decision_engine (Step 11) and _execute_campaign (Step 12 execution)
- If a customer requests GDPR redaction between scheduling and execution, the campaign should be cancelled
- **Watch:** Not directly testable in this flow, but worth noting

### GAP-10: messages.message_id NULL for Recent Messages
- Many recent messages have `message_id = null` (the external provider message ID)
- This could affect tracking and attribution
- **Watch:** Whether the new post_purchase message gets a proper message_id

### GAP-11 (BILLING): revenue_attributions Missing Key Columns
- The INSERT in attribution_service.py only writes: `id, order_id, message_id, attributed_amount, attribution_model, attributed_at`
- The table has columns `store_id, customer_id, attributed_revenue, attribution_window_days, attribution_reason, is_billable` that are NEVER populated (`campaign_id` not needed yet per product decision)
- This means analytics queries filtering by `store_id` or `customer_id` on `revenue_attributions` will return NULL/missing data
- **Severity:** High — analytics and reporting are broken for revenue attributions

### GAP-12 (BILLING): billing_events.plan_type Mismatch with plan_id
- Current billing_events show `plan_type='growth'` for older events but `plan_id` points to the Starter plan UUID (4961ace7)
- The `plan_type` is denormalized and may not match the actual plan referenced by `plan_id`
- This happens because `plan_type` is set from the plan slug at attribution time, but `plan_id` was backfilled from subscriptions
- **Severity:** Medium — could cause confusion in billing reports

### GAP-13 (BILLING): First Month Free Window Calculation
- `original_subscription_started_at = 2026-04-11` → first month free expires around 2026-05-11
- The code checks `days_since_period_start <= 30` using `original_subscription_started_at`
- But if the subscription was downgraded/upgraded, `original_subscription_started_at` is preserved while `current_period_start` changes
- **Watch:** After May 11, billing should switch from "first_month_free" to normal fee calculation

### ~~GAP-14 (BILLING): Duplicate store_billing_summaries~~ — DISMISSED
- Multiple billing summaries are expected behavior when switching plans — old summaries get closed/archived, new ones are created for the new billing period
- The 4 "closed" entries with `ai_messages_sent=0, emails_sent=0` are from plan transition periods
- The 1 "open" entry with actual metrics is the active billing period — this is correct

### ~~GAP-15 (BILLING): Attribution Skipped When No Clicked Email~~ — DISMISSED
- Intended behavior — last-touch click attribution model only attributes to clicked emails

### GAP-16 (BILLING): billing_events.created_at Timezone Inconsistency
- Some billing_events have `created_at` with timezone info, others may not
- Migration 021 was supposed to fix this, but the `billed_at` column default is `NOW()` which may not include timezone
- **Watch:** Check the `created_at` and `billed_at` values after the new trigger

### Additional Billing Inspection Checks

### Check 11: Invoice Record
```sql
SELECT id, store_id, subscription_id, number, status, amount, currency, description, order_reference, recovered_amount, fee_percentage, shopify_billing_period_end, created_at
FROM invoices
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** New invoice with status='paid' (first_month_free), amount=0.00

### Check 12: Billing Summary Update
```sql
SELECT id, store_id, billing_period_start, billing_period_end, total_recovered_revenue, free_tier_remaining, billable_revenue, calculated_fee, ai_messages_sent, emails_sent, status, first_month_free_active, updated_at
FROM store_billing_summaries
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND status = 'open';
```
**Expected:** total_recovered_revenue increased by order amount, emails_sent incremented

### Check 13: Revenue Attribution Completeness
```sql
SELECT ra.id, ra.order_id, ra.message_id, ra.attributed_amount, ra.attribution_model, ra.attributed_at,
       o.external_order_id, o.total_amount
FROM revenue_attributions ra
JOIN orders o ON ra.order_id = o.id
WHERE o.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
ORDER BY ra.attributed_at DESC LIMIT 5;
```
**Expected:** New attribution record IF there was a clicked email within 7 days

### Check 14: ai_decisions.revenue_amount Update
```sql
SELECT id, campaign_type, message_status, revenue_amount, created_at
FROM ai_decisions
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND revenue_amount IS NOT NULL
ORDER BY created_at DESC LIMIT 5;
```
**Expected:** The attributed decision should have revenue_amount populated
