# Post_Purchase Campaign Flow Analysis & Inspection Plan

## Store: `c0bd2655-f86e-4441-bf59-a7080e72f3e5` (yona-prod)

---

## Part 1: Complete Flow Analysis (Column-Level DB Operations)

### Step 1: Shopify Webhook → Event Record
**Trigger**: Shopify `orders/create` webhook hits `/api/v1/webhooks/shopify`

**Service**: `EventProcessor.process_event()`
**DB Tables Written**:
- `events` → INSERT: `id(uuid)`, `store_id(uuid)`, `customer_id(uuid|null)`, `event_type(varchar)="purchase_completed"`, `occurred_at(timestamptz)`, `payload(jsonb)`, `created_at(timestamptz)`, `external_event_id(varchar|null)`

**DB Tables Read**:
- `stores` → SELECT: `id`, `status`, `paused`, `domain`, `tenant_id`, `platform_store_id`, `access_token`
- `customers` → SELECT/UPSERT: `id`, `store_id`, `email`, `first_name`, `last_name`, `email_opt_in`, `external_customer_id`, `platform_customer_id`

### Step 2: Customer State Transition
**Service**: `CustomerStateManager.process_event_transition()`
**DB Tables Written**:
- `customer_journey_state` → UPSERT: `store_id(uuid)`, `customer_id(uuid)`, `current_state(varchar)="purchased"`, `previous_state(varchar)`, `transition_reason(varchar)="purchase_completed"`, `entered_at(timestamptz)`, `updated_at(timestamptz)`, `metadata(jsonb|null)`

### Step 3: Campaign Superseding
**Service**: `CampaignSupersedeService.handle_event_superseding()`
**DB Tables Read**:
- `campaign_execution` → SELECT: `id`, `status`, `campaign_type`, `customer_id`, `store_id` WHERE `status IN ('pending','processing')` AND `campaign_type IN ('cart_abandonment','checkout_abandonment','browse_abandonment')`

**DB Tables Written**:
- `campaign_execution` → UPDATE: `status="cancelled"`, `error_message="Superseded by purchase_completed"`

### Step 4: AI Decision Engine
**Service**: `AIDecisionEngine.process_event()` → `make_decision()`

**DB Tables Read**:
- `stores` → SELECT: `id`, `status`, `paused`, `tenant_id`, `domain`, `frequency_caps`, `access_token`
- `customers` → SELECT: `id`, `email`, `first_name`, `last_name`, `email_opt_in`, `last_order_at`, `redacted_at`
- `email_preferences` → SELECT: `customer_id`, `store_id`, `post_purchase(bool)`, `marketing(bool)`, `all_marketing(bool)`
- `customer_journey_state` → SELECT: `current_state`, `customer_id`, `store_id`
- `campaign_execution` → SELECT: count of recent campaigns for fatigue check
- `messages` → SELECT: recent sends for frequency cap check

**Decision Logic**:
- `_determine_campaign_type()`: `purchase_completed` → `CampaignType.POST_PURCHASE`
- `_apply_business_rules()`: checks `email_preferences.post_purchase = True`
- `_check_higher_priority_pending()`: post_purchase has priority 1 (independent lifecycle, never superseded)
- Fatigue check: frequency caps from `stores.frequency_caps`

### Step 5: Campaign Scheduling
**Service**: `CampaignScheduler.schedule_campaign()`

**DB Tables Written** (3 inserts in sequence):
1. `ai_contexts` → INSERT: `id(uuid)`, `store_id(uuid)`, `customer_id(uuid)`, `trigger_event_id(uuid|null)`, `context_payload(jsonb)`, `created_at(timestamptz)`
2. `ai_decisions` → INSERT: `id(uuid)`, `context_id(uuid)`, `store_id(uuid)`, `customer_id(uuid)`, `customer_email(varchar)`, `customer_name(varchar)`, `decision_type(varchar)="send"`, `campaign_type(varchar)="post_purchase"`, `channel(varchar)="email"`, `scheduled_at(timestamptz)`, `decision_reason(text)`, `message_status(varchar)`, `created_at(timestamptz)`
3. `campaign_execution` → INSERT: `id(uuid)`, `decision_id(uuid)`, `context_id(uuid)`, `store_id(uuid)`, `customer_id(uuid)`, `campaign_type(varchar)="post_purchase"`, `scheduled_at(timestamptz)`, `status(varchar)="pending"`, `created_at(timestamptz)`, `updated_at(timestamptz)`

**Delay Calculation**:
- Default: `POST_PURCHASE_DELAY_DAYS=1` (from config.py V1.1)
- Fallback in scheduler: 7 days if settings not loaded
- AI optimal time override: if `context.decision.scheduled_at` is provided

### Step 6: Scheduler Polling (every 60s)
**Service**: `CampaignScheduler._process_scheduled_campaigns()`

**DB Tables Read**:
- `campaign_execution` → SELECT: `id`, `decision_id`, `context_id`, `store_id`, `campaign_type`, `scheduled_at`, `status` WHERE `status='pending'` AND `scheduled_at <= NOW()` FOR UPDATE SKIP LOCKED

**DB Tables Written**:
- `campaign_execution` → UPDATE: `status="processing"`, `executed_at=NOW()`

### Step 7: Campaign Execution
**Service**: `CampaignScheduler._execute_campaign()` → `EnhancedAIAgentService.execute_scheduled_campaign()`

**DB Tables Read**:
- `ai_contexts` → SELECT: `context_payload(jsonb)` by `context_id`
- `email_preferences` → SELECT: `post_purchase(bool)`, `cart_abandonment(bool)`, `browse_abandonment(bool)`, `repeat_purchase(bool)`, `marketing(bool)` (re-check before send)
- `stores` → SELECT: `id`, `tenant_id`, `platform_store_id` (refresh store data)
- `content_templates` → SELECT: `id`, `subject_tpl`, `body_tpl`, `brand_voice` WHERE `campaign_type='post_purchase'`

**DB Tables Written**:
- `campaign_execution` → UPDATE: `status="completed"`, `executed_at=NOW()`, `completed_at=NOW()`, `message_id(uuid)`, `error_message=null`
  OR `status="failed"`, `executed_at=NOW()`, `error_message(text)`
  OR `status="cancelled"`, `error_message(reason)`

### Step 8: Message Generation & Send
**Service**: `EnhancedAIAgentService._execute_message()`

**DB Tables Read**:
- `content_templates` → SELECT: template by `campaign_type='post_purchase'`
- `customers` → SELECT: `email`, `first_name`, `last_name`
- `orders` → SELECT: latest order for variable building
- `post_purchase_settings` → SELECT: `enabled`, `delay_days`, `enable_recommendations`, `enable_review_cta`, `max_recommendations` (TABLE DOESN'T EXIST in local DB)

**DB Tables Written**:
- `messages` → INSERT: `id(uuid)`, `store_id(uuid)`, `customer_id(uuid)`, `decision_id(uuid)`, `channel(varchar)="email"`, `status(varchar)="sent"`, `sent_at(timestamptz)`, `content_template_id(uuid)`, `campaign_type(varchar)="post_purchase"`

**External API Calls**:
- SendGrid API: sends email
- OpenAI API: generates personalized content (bridge text, product recommendations)

### Step 9: Post-Send Tracking
**DB Tables Written** (via webhook callbacks):
- `messages` → UPDATE: `opened_at(timestamptz)`, `clicked_at(timestamptz)`, `status="opened"/"clicked"/"delivered"`
- `tracking_links` → INSERT: link tracking records
- `click_events` → INSERT: click tracking records
- `billing_events` → INSERT: revenue attribution (if click leads to purchase)

---

## Part 2: Current Database State (Pre-Trigger Snapshot)

### Store
| Column | Value |
|--------|-------|
| id | c0bd2655-f86e-4441-bf59-a7080e72f3e5 |
| name | yona-prod |
| domain | yona-prod.myshopify.com |
| status | active |
| paused | False |
| tenant_id | ee0f1fd7-11d1-464c-a8e5-16e27a6b439e |
| platform_store_id | 99472933152 |

### Customer (only 1 customer)
| Column | Value |
|--------|-------|
| id | 0c0aaf31-57ac-4e71-bca8-05820a31ec1c |
| email | (exists) |
| email_opt_in | True |
| redacted_at | None |

### Email Preferences
| Column | Value |
|--------|-------|
| post_purchase | **True** |
| marketing | **False** |
| all_marketing | **False** |
| unsubscribed_at | 2026-04-28 06:48:29 |

### Customer Journey State
| Column | Value |
|--------|-------|
| current_state | **checkout_active** |
| previous_state | purchased |
| transition_reason | checkout_started |

### Campaign Execution Stats (post_purchase)
| Status | Count |
|--------|-------|
| total | 29 |
| completed | 26 |
| failed | 3 |
| pending | 0 |
| cancelled | 0 |

### Message Stats (post_purchase)
| Status | Count |
|--------|-------|
| total | 15 |
| sent | 11 |
| opened | 1 |
| clicked | 3 |
| delivered | 0 |

### Failed Campaign Executions
All 3 failed with the same error:
```
(psycopg2.errors.UndefinedColumn) 关系 "ai_decisions" 的 "updated_at" 字段不存在
```
This was a historical bug where code tried to UPDATE `ai_decisions.updated_at` but the column didn't exist. The column has since been removed from the schema.

### Content Templates (post_purchase)
4 templates exist: playful, professional, minimal, friendly

---

## Part 3: Identified Issues & Gaps

### GAP-PP1: `post_purchase_settings` Table Missing
The migration `add_post_purchase_v1_1_tables.py` defines this table but it **doesn't exist** in the local database. The `PostPurchaseVariableBuilder` reads from this table for per-store config (`enabled`, `delay_days`, `enable_recommendations`, `enable_review_cta`, `max_recommendations`). Without it, the code falls back to defaults.

**Impact**: Per-store post_purchase customization is not functional.

### GAP-PP2: `customer_journey_state.current_state = checkout_active` After Purchase
The customer's current state is `checkout_active` even though the last event was `purchase_completed` at 18:29. This means:
- A new `checkout_started` event at 18:34 overwrote the `purchased` state
- The customer is now in `checkout_active` instead of `purchased`
- This could affect campaign eligibility: `get_campaign_eligibility()` returns `post_purchase: True` only for `PURCHASED` state

**Impact**: If a customer starts a new checkout after purchasing, they may not be eligible for post_purchase campaigns.

### GAP-PP3: `email_preferences.marketing = False` but `post_purchase = True`
The customer has `marketing = False` and `all_marketing = False`, and has `unsubscribed_at = 2026-04-28 06:48:29`. However, `post_purchase = True`. This is a potential inconsistency — the customer unsubscribed from marketing but is still opted into post_purchase.

**Impact**: Transactional emails (post_purchase) are correctly separate from marketing, but the `unsubscribed_at` timestamp suggests the customer tried to unsubscribe from everything. Need to verify if the unsubscribe flow correctly preserves `post_purchase`.

### GAP-PP4: `ai_contexts` With `store_id = NULL`
One context record (`a2e0a108`) has `store_id = NULL`, which breaks the FK relationship and could cause issues when the scheduler tries to look up store data.

### GAP-PP5: `campaign_execution.message_id = NULL` for Completed Campaigns
Several completed campaign executions have `message_id = NULL` and `msg_status = NULL`, meaning the campaign was marked "completed" but no message was actually sent. This is a data integrity issue — completed campaigns should have a message_id.

### GAP-PP6: Duplicate `scheduled_at` Values
Multiple campaign executions share the same `scheduled_at = 2026-04-09 19:33:43.320248+08:00`, suggesting they were all scheduled at the same time for the same customer. This could indicate a bug where multiple campaigns are created for a single purchase event.

### GAP-PP7: `messages` Table Missing Key Columns
The `messages` table doesn't have `subject`, `content`, or `is_ai_generated` columns that the ORM model references. The actual schema only has: `id`, `store_id`, `customer_id`, `decision_id`, `channel`, `status`, `sent_at`, `opened_at`, `clicked_at`, `content_template_id`, `campaign_type`.

**Impact**: Email content and subject are not stored in the database, making debugging and audit impossible.

### GAP-PP8: `email_preferences.unsubscribed_at` Type Mismatch
The `email_preferences.unsubscribed_at`, `created_at`, and `updated_at` columns are `timestamp without time zone`, while all other billing/campaign tables use `timestamp with time zone`.

### GAP-PP9: Events With `customer_id = NULL`
Several `purchase_completed` events have `customer_id = NULL`, which means the decision engine can't process them (it requires both `store_id` and `customer_id`). These events are effectively lost.

---

## Part 4: Inspection Plan (When You Trigger a New Post_Purchase Campaign)

### Pre-Trigger Checklist
1. Verify `stores.status = 'active'` and `stores.paused = False`
2. Verify `email_preferences.post_purchase = True` for the target customer
3. Verify `customer_journey_state.current_state` allows post_purchase eligibility
4. Verify `content_templates` has post_purchase templates
5. Verify the scheduler is running (check `/api/v1/scheduler/status`)

### Trigger Action
Place a new order on the yona-prod Shopify store, which will fire the `orders/create` webhook.

### Post-Trigger Inspection Steps

#### Step 1: Check Event Record (immediate)
```sql
SELECT * FROM events 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
AND event_type = 'purchase_completed' 
ORDER BY created_at DESC LIMIT 1;
```
**Verify**: `customer_id` is NOT NULL, `payload` contains order data

#### Step 2: Check Customer Journey State (immediate)
```sql
SELECT * FROM customer_journey_state 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```
**Verify**: `current_state = 'purchased'`, `transition_reason = 'purchase_completed'`

#### Step 3: Check Campaign Superseding (immediate)
```sql
SELECT * FROM campaign_execution 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
AND status = 'cancelled' 
ORDER BY updated_at DESC LIMIT 5;
```
**Verify**: Any pending abandonment campaigns were cancelled

#### Step 4: Check AI Context (immediate)
```sql
SELECT id, store_id, customer_id, trigger_event_id, created_at 
FROM ai_contexts 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
ORDER BY created_at DESC LIMIT 1;
```
**Verify**: `store_id` is NOT NULL, `trigger_event_id` references a real event

#### Step 5: Check AI Decision (immediate)
```sql
SELECT * FROM ai_decisions 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
AND campaign_type = 'post_purchase' 
ORDER BY created_at DESC LIMIT 1;
```
**Verify**: `decision_type = 'send'`, `campaign_type = 'post_purchase'`, `scheduled_at` is ~1 day in future

#### Step 6: Check Campaign Execution (immediate)
```sql
SELECT * FROM campaign_execution 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
AND campaign_type = 'post_purchase' 
AND status = 'pending' 
ORDER BY created_at DESC LIMIT 1;
```
**Verify**: `status = 'pending'`, `scheduled_at` matches ai_decisions, `decision_id` and `context_id` are set

#### Step 7: Check Order Record (immediate)
```sql
SELECT * FROM orders 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
ORDER BY ordered_at DESC LIMIT 1;
```
**Verify**: New order exists with correct `total_amount` and `customer_id`

#### Step 8: Wait for Scheduled Time + Execute (after delay)
After the scheduled time passes, check:
```sql
SELECT ce.*, m.status as msg_status, m.sent_at 
FROM campaign_execution ce
LEFT JOIN messages m ON m.id = ce.message_id
WHERE ce.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
AND ce.campaign_type = 'post_purchase' 
ORDER BY ce.created_at DESC LIMIT 1;
```
**Verify**: `ce.status = 'completed'`, `m.status = 'sent'`, `m.sent_at` is set

#### Step 9: Cross-Validate Relationships
```sql
SELECT 
    ce.id as execution_id,
    ce.status as execution_status,
    ad.id as decision_id,
    ad.decision_type,
    ad.campaign_type,
    ad.message_status,
    ac.id as context_id,
    ac.trigger_event_id,
    ac.store_id as context_store_id,
    m.id as message_id,
    m.status as message_status,
    m.sent_at
FROM campaign_execution ce
JOIN ai_decisions ad ON ad.id = ce.decision_id
JOIN ai_contexts ac ON ac.id = ce.context_id
LEFT JOIN messages m ON m.id = ce.message_id
WHERE ce.store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
AND ce.campaign_type = 'post_purchase'
ORDER BY ce.created_at DESC LIMIT 1;
```
**Verify**: All FK references are valid, `context_store_id` is NOT NULL

#### Step 10: Check for Duplicate Scheduling
```sql
SELECT scheduled_at, COUNT(*) 
FROM campaign_execution 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
AND campaign_type = 'post_purchase' 
AND status = 'pending'
GROUP BY scheduled_at 
HAVING COUNT(*) > 1;
```
**Verify**: No duplicate scheduled campaigns for the same time

### Specific Things to Watch For
1. **customer_id NULL in events** — If the webhook doesn't include customer data, the event will have NULL customer_id and the decision engine will skip it
2. **Duplicate campaign scheduling** — Multiple campaigns created for a single purchase
3. **Journey state not transitioning to 'purchased'** — If a concurrent checkout_started event overwrites the state
4. **Email preference re-check failure** — If customer opts out between scheduling and execution
5. **post_purchase_settings table missing** — Variable builder may fail or use incorrect defaults
6. **ai_contexts.store_id NULL** — If context is stored without store_id, execution will fail
7. **message_id NULL on completed execution** — Campaign marked complete but no message sent
