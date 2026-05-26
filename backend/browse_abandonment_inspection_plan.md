# Browse Abandonment Campaign Inspection Plan

## Store Information
- **Store ID**: `c0bd2655-f86e-4441-bf59-a7080e72f3e5`
- **Store Name**: yona-prod
- **Domain**: yona-prod.myshopify.com
- **Status**: active (not paused)
- **Frequency Caps**: daily: 50, weekly: 1000
- **Brand Tone**: friendly
- **Tenant Plan**: free

---

## Current Database Snapshot (Pre-Trigger)

### 1. Store Configuration
```json
{
  "id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
  "name": "yona-prod",
  "domain": "yona-prod.myshopify.com",
  "status": "active",
  "paused": false,
  "frequency_caps": {"daily": 50, "weekly": 1000},
  "brand_tone": "friendly"
}
```

### 2. Customers (5 total, 4 opted-in)
| ID | External ID | Email | First Name | Last Name | Email Opt-In | SMS Opt-In |
|----|-------------|-------|------------|-----------|--------------|------------|
| 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | 10230848192800 | yongxie398@gmail.com | steven | xie | true | false |
| 68a2c1ec-933c-49e4-8b86-11ac1ff66074 | test_1775399486.965232 | test_return@example.com | Updated | Return | true | true |
| f1d188a3-2f91-4dc3-af68-977645d9c51a | test_1775440345.687418 | test_return@example.com | Updated | Return | true | true |
| 192f808e-14f8-457b-adfd-f3e5a4752c67 | test_complete_123 | changed@example.com | Changed | Payload | false | false |
| fca4330b-c95f-40d1-862c-4be8f6e02ac8 | test_1775448119.176568 | test_return@example.com | Updated | Return | true | true |

### 3. Recent Events (Last 24 hours)
**NONE** - No events recorded in the last 24 hours.

### 4. Product View Sessions (Active)
**NONE** - No active product view sessions within the 1-hour window.

### 5. Customer Journey States
| Customer ID | Current State | Previous State | Transition Reason | Entered At |
|-------------|---------------|----------------|-------------------|------------|
| 0c0aaf31-57ac-4e71-bca8-05820a31ec1c | purchased | checkout_active | purchase_completed | 2026-04-14T07:32:18.760Z |

### 6. Pending Campaigns
**NONE** - No pending campaigns in campaign_execution table.

### 7. Recent Messages (Last 7 days)
**NONE** - No messages sent in the last 7 days.

### 8. Content Templates for Browse Abandonment
| ID | Campaign Type | Subject Template |
|----|---------------|------------------|
| d68949d3-7292-4fa7-8f9f-6628837618e1 | browse_abandonment | Take another look, {first_name}! |
| 08fa2eda-911a-442a-b9bb-c5faaf04d9da | browse_abandonment | You recently viewed this |
| bf37af99-41b7-4d77-8806-044f18e3695b | browse_abandonment | Still thinking about it, {first_name}? |
| 47ca321b-77b1-4475-836c-2d0445951326 | browse_abandonment | {first_name}, your {product_name} misses you! |

---

## Browse Abandonment Campaign Flow Analysis

### Complete Data Flow

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         BROWSE ABANDONMENT CAMPAIGN FLOW                         │
└─────────────────────────────────────────────────────────────────────────────────┘

[1] PRODUCT VIEW EVENT (Frontend/Shopify)
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│ EVENT PROCESSOR (event_processor.py)                                             │
│ ─────────────────────────────────────                                            │
│ • Receives product_view event                                                    │
│ • Validates and normalizes event data                                            │
│ • Creates event record in `events` table                                         │
│ • Calls product_view_tracker.add_product_view()                                  │
│ • Triggers decision engine (_trigger_decision_engine)                            │
└─────────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│ PRODUCT VIEW TRACKER (product_view_tracker.py)                                   │
│ ──────────────────────────────────────────────                                   │
│ • Gets or creates active session (1-hour window)                                 │
│ • Adds product_id to session's product_ids array                                 │
│ • Updates last_activity_at timestamp                                             │
│ • Table: `product_view_sessions`                                                 │
│   - id, customer_id, store_id, session_started_at, last_activity_at, product_ids │
└─────────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│ AI DECISION ENGINE (ai_decision_engine.py)                                       │
│ ──────────────────────────────────────────                                       │
│ • _determine_campaign_type() → returns BROWSE_ABANDONMENT                        │
│ • _apply_business_rules():                                                       │
│   - Rule 1: Check email_opt_in = true                                            │
│   - Rule 3: Check product_view count >= 2 (via product_view_tracker)             │
│   - Rule 4: Check email engagement < 50                                          │
│ • _check_fatigue_limits(): Check messages_24h < daily cap                        │
│ • _check_higher_priority_pending(): Check for cart/checkout campaigns            │
│ • Returns SEND decision if all rules pass                                        │
└─────────────────────────────────────────────────────────────────────────────────┘
    │
    ▼ (if decision = SEND)
┌─────────────────────────────────────────────────────────────────────────────────┐
│ CAMPAIGN SCHEDULER (campaign_scheduler.py)                                       │
│ ──────────────────────────────────────────                                       │
│ • schedule_campaign() called with 4-hour delay (BROWSE_ABANDONMENT_DELAY_HOURS)  │
│ • Creates context in `ai_contexts` table                                         │
│ • Creates decision in `ai_decisions` table                                       │
│ • Creates execution record in `campaign_execution` table (status: pending)       │
└─────────────────────────────────────────────────────────────────────────────────┘
    │
    ▼ (after 4-hour delay)
┌─────────────────────────────────────────────────────────────────────────────────┐
│ SCHEDULER RUNNER (_process_scheduled_campaigns)                                  │
│ ───────────────────────────────────────────────                                  │
│ • Finds pending campaigns where scheduled_at <= NOW()                            │
│ • Updates status to 'processing'                                                 │
│ • Calls enhanced_ai_agent.execute_scheduled_campaign()                           │
└─────────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│ ENHANCED AI AGENT (enhanced_ai_agent.py)                                         │
│ ────────────────────────────────────────                                         │
│ • Generates personalized content using AI                                        │
│ • Selects content template from `content_templates`                              │
│ • Creates message record in `messages` table (status: pending)                   │
│ • Calls messaging_service.send_message()                                         │
└─────────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│ MESSAGING SERVICE (messaging_service.py)                                         │
│ ────────────────────────────────────────                                         │
│ • Sends email via email provider                                                 │
│ • Updates message status to 'sent'                                               │
│ • Updates campaign_execution status to 'completed'                               │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## Database Operations (Column-Level)

### Table 1: `events`
**Purpose**: Store all incoming events from Shopify/frontend

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| id | UUID | INSERT | Auto-generated event ID |
| store_id | UUID | INSERT | Store UUID (c0bd2655-f86e-4441-bf59-a7080e72f3e5) |
| customer_id | UUID | INSERT | Customer UUID from lookup |
| event_type | VARCHAR | INSERT | 'product_view' |
| occurred_at | TIMESTAMP | INSERT | Event timestamp |
| payload | JSONB | INSERT | Product data, customer data, etc. |
| created_at | TIMESTAMP | INSERT | Auto-generated |

**Trigger**: On product_view event

---

### Table 2: `product_view_sessions`
**Purpose**: Track unique products viewed per customer session

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| id | UUID | INSERT/UPDATE | Session ID (new or existing) |
| customer_id | UUID | INSERT | Customer UUID |
| store_id | UUID | INSERT | Store UUID |
| session_started_at | TIMESTAMP | INSERT | When session started |
| last_activity_at | TIMESTAMP | UPDATE | Updated on each product view |
| product_ids | JSONB | UPDATE | Array of product IDs appended |

**Trigger**: On each product_view event
**Business Rule**: Minimum 2 unique products required for browse abandonment eligibility

---

### Table 3: `ai_contexts`
**Purpose**: Store context data for AI decision making

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| id | UUID | INSERT | Auto-generated context ID |
| store_id | UUID | INSERT | Store UUID |
| customer_id | UUID | INSERT | Customer UUID |
| trigger_event_id | UUID | INSERT | Reference to events.id |
| context_payload | JSONB | INSERT | Full context (customer, store, behavioral, fatigue) |
| created_at | TIMESTAMP | INSERT | Auto-generated |

**Trigger**: When campaign is scheduled (SEND decision)

---

### Table 4: `ai_decisions`
**Purpose**: Store AI decisions (send/skip)

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| id | UUID | INSERT | Auto-generated decision ID |
| context_id | UUID | INSERT | Reference to ai_contexts.id |
| decision_type | VARCHAR | INSERT | 'send' or 'skip' |
| campaign_type | VARCHAR | INSERT | 'browse_abandonment' |
| channel | VARCHAR | INSERT | 'email' |
| scheduled_at | TIMESTAMP | INSERT | When to execute (NOW + 4 hours) |
| decision_reason | TEXT | INSERT | Why this decision was made |
| store_id | UUID | INSERT | Store UUID |
| created_at | TIMESTAMP | INSERT | Auto-generated |

**Trigger**: When AI decision engine returns SEND

---

### Table 5: `campaign_execution`
**Purpose**: Track scheduled campaign executions

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| id | UUID | INSERT | Auto-generated execution ID |
| decision_id | UUID | INSERT | Reference to ai_decisions.id |
| store_id | UUID | INSERT | Store UUID |
| customer_id | UUID | INSERT | Customer UUID |
| campaign_type | VARCHAR | INSERT | 'browse_abandonment' |
| status | VARCHAR | INSERT/UPDATE | 'pending' → 'processing' → 'completed'/'failed' |
| scheduled_at | TIMESTAMP | INSERT | When to execute |
| executed_at | TIMESTAMP | UPDATE | When execution started |
| completed_at | TIMESTAMP | UPDATE | When execution finished |
| error_message | TEXT | UPDATE | Error details if failed |
| message_id | UUID | UPDATE | Reference to messages.id (on success) |
| context_id | UUID | INSERT | Reference to ai_contexts.id |
| created_at | TIMESTAMP | INSERT | Auto-generated |
| updated_at | TIMESTAMP | UPDATE | Auto-updated |

**Trigger**: When campaign is scheduled, and during execution

---

### Table 6: `messages`
**Purpose**: Store message records for delivery tracking

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| id | UUID | INSERT | Auto-generated message ID |
| store_id | UUID | INSERT | Store UUID |
| customer_id | UUID | INSERT | Customer UUID |
| decision_id | UUID | INSERT | Reference to ai_decisions.id |
| channel | VARCHAR | INSERT | 'email' |
| status | VARCHAR | INSERT/UPDATE | 'pending' → 'sent' → 'delivered'/'opened'/'clicked' |
| sent_at | TIMESTAMP | UPDATE | When email was sent |
| delivered_at | TIMESTAMP | UPDATE | When email was delivered |
| opened_at | TIMESTAMP | UPDATE | When email was opened |
| clicked_at | TIMESTAMP | UPDATE | When email was clicked |
| error_details | TEXT | UPDATE | Error details if failed |
| message_id | VARCHAR | UPDATE | External message ID from email provider |
| subject | TEXT | INSERT | Email subject line |
| content | TEXT | INSERT | Email body content |
| content_template_id | UUID | INSERT | Reference to content_templates.id |
| campaign_type | VARCHAR | INSERT | 'browse_abandonment' |
| is_ai_generated | BOOLEAN | INSERT | true |
| created_at | TIMESTAMP | INSERT | Auto-generated |

**Trigger**: When campaign is executed and email is generated

---

### Table 7: `customer_journey_state`
**Purpose**: Track customer state in the journey

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| store_id | UUID | INSERT/UPDATE | Store UUID |
| customer_id | UUID | INSERT/UPDATE | Customer UUID |
| current_state | VARCHAR | UPDATE | 'browsing', 'cart_active', 'checkout_active', 'purchased' |
| previous_state | VARCHAR | UPDATE | Previous state value |
| transition_reason | VARCHAR | UPDATE | Reason for transition |
| entered_at | TIMESTAMP | UPDATE | When entered current state |
| updated_at | TIMESTAMP | UPDATE | Last update timestamp |
| metadata | JSONB | UPDATE | Additional metadata |

**Trigger**: On state transitions (product_view doesn't change state, stays in 'browsing')

---

### Table 8: `fatigue_state`
**Purpose**: Track message fatigue per customer

| Column | Type | Operation | Description |
|--------|------|-----------|-------------|
| store_id | UUID | INSERT/UPDATE | Store UUID |
| customer_id | UUID | INSERT/UPDATE | Customer UUID |
| messages_24h | INTEGER | UPDATE | Count of messages in last 24 hours |
| messages_7d | INTEGER | UPDATE | Count of messages in last 7 days |
| last_sent_at | TIMESTAMP | UPDATE | When last message was sent |

**Trigger**: Read during decision making, updated when message is sent

---

## Expected Data Changes After Browse Abandonment Trigger

### Scenario: Customer views 2+ products, triggering browse abandonment

#### Step 1: First Product View
**Expected Changes:**
- `events`: 1 new record (event_type='product_view')
- `product_view_sessions`: 1 new session record with 1 product in product_ids
- `customer_journey_state`: No change (stays in current state)

#### Step 2: Second Product View (within 1 hour)
**Expected Changes:**
- `events`: 1 new record (event_type='product_view')
- `product_view_sessions`: UPDATE - product_ids now has 2 products
- AI Decision Engine: Returns SEND decision
- `ai_contexts`: 1 new record with full context
- `ai_decisions`: 1 new record (decision_type='send', campaign_type='browse_abandonment')
- `campaign_execution`: 1 new record (status='pending', scheduled_at=NOW+4hours)

#### Step 3: After 4-Hour Delay (Scheduler Execution)
**Expected Changes:**
- `campaign_execution`: UPDATE status='processing' → 'completed'
- `messages`: 1 new record (status='pending' → 'sent')
- `fatigue_state`: UPDATE messages_24h, messages_7d, last_sent_at

---

## Pre-Trigger Verification Checklist

Before triggering the browse abandonment campaign, verify:

- [ ] Store status is 'active' and not paused
- [ ] Customer has email_opt_in = true
- [ ] No pending campaigns for the same customer
- [ ] Customer fatigue limits not exceeded
- [ ] Content templates exist for browse_abandonment
- [ ] Product view sessions table exists and is accessible

---

## Post-Trigger Verification Queries

After triggering the browse abandonment campaign, run these queries to verify:

### 1. Verify Event Creation
```sql
SELECT * FROM events 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid 
AND event_type = 'product_view'
ORDER BY occurred_at DESC LIMIT 5;
```

### 2. Verify Product View Session
```sql
SELECT * FROM product_view_sessions 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid
ORDER BY last_activity_at DESC LIMIT 5;
```

### 3. Verify AI Context
```sql
SELECT * FROM ai_contexts 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid
ORDER BY created_at DESC LIMIT 5;
```

### 4. Verify AI Decision
```sql
SELECT * FROM ai_decisions 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid
ORDER BY created_at DESC LIMIT 5;
```

### 5. Verify Campaign Execution
```sql
SELECT * FROM campaign_execution 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid
ORDER BY created_at DESC LIMIT 5;
```

### 6. Verify Messages
```sql
SELECT * FROM messages 
WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'::uuid
ORDER BY created_at DESC LIMIT 5;
```

---

## Success Criteria

The browse abandonment campaign is considered **CORRECT** if:

1. **Event Processing**: Product view events are correctly stored in `events` table
2. **Session Tracking**: Product views are tracked in `product_view_sessions` with accurate product count
3. **Decision Making**: AI Decision Engine correctly identifies browse abandonment and returns SEND decision when:
   - Customer has email_opt_in = true
   - At least 2 unique products viewed
   - Fatigue limits not exceeded
   - No higher priority campaigns pending
4. **Scheduling**: Campaign is scheduled with 4-hour delay in `campaign_execution`
5. **Execution**: After delay, campaign executes and creates message in `messages` table
6. **Delivery**: Email is sent and message status updates to 'sent'

---

## Potential Issues to Watch For

1. **Product Count < 2**: Browse abandonment requires minimum 2 unique products
2. **Customer State**: If customer is in 'cart_active' or 'checkout_active', browse abandonment may be superseded
3. **Fatigue Limits**: Daily/weekly message caps may prevent sending
4. **Missing Templates**: Content templates must exist for browse_abandonment
5. **Control Group**: 10% of customers are in control group (no AI messages)
6. **Session Expiry**: 1-hour session window - views must be within this window

---

## Next Steps

1. Trigger browse abandonment by sending 2+ product_view events for a customer
2. Wait for the 4-hour scheduling delay (or manually adjust for testing)
3. Execute the verification queries above
4. Compare actual results with expected results
5. Identify any gaps or issues
