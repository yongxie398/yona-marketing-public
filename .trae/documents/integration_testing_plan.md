# Integration Testing Plan for Yona Marketing AI Revenue Agent

## Document Information
- **Version**: 1.0
- **Date**: 2026-03-30
- **Author**: AI Assistant
- **Status**: Draft - Pending Review

---

## Table of Contents
1. [Executive Summary](#1-executive-summary)
2. [Testing Strategy](#2-testing-strategy)
3. [Functional Integration Tests](#3-functional-integration-tests)
4. [Non-Functional Integration Tests](#4-non-functional-integration-tests)
5. [Database Operation Flows](#5-database-operation-flows)
6. [Test Execution Plan](#6-test-execution-plan)
7. [Success Criteria & Reporting](#7-success-criteria--reporting)

---

## 1. Executive Summary

### 1.1 Application Overview
Yona Marketing is an AI-powered marketing and sales service for e-commerce platforms. The application provides:
- **Multi-tenant architecture** supporting multiple stores
- **AI Decision Engine** for personalized messaging
- **Event Processing** for real-time commerce events
- **Campaign Management** with A/B testing
- **Revenue Attribution** tracking
- **Billing & Subscription** management

### 1.2 Testing Scope
This integration testing plan covers:
- End-to-end functional workflows
- Database transaction integrity
- API integration points
- Third-party service integrations (Shopify, Email providers, AI services)
- Performance under load
- Security and authentication

### 1.3 Testing Approach
Following industry best practices:
- **Test Pyramid**: Unit → Integration → E2E
- **Shift-Left Testing**: Early detection of integration issues
- **Contract Testing**: Verify API contracts between services
- **Data Integrity Testing**: Ensure database consistency

---

## 2. Testing Strategy

### 2.1 Testing Levels

```
┌─────────────────────────────────────────────────────────────┐
│                    E2E Tests (10%)                          │
│         Full user journeys across all systems               │
├─────────────────────────────────────────────────────────────┤
│                Integration Tests (30%)                      │
│      Service-to-service, API, Database interactions         │
├─────────────────────────────────────────────────────────────┤
│                   Unit Tests (60%)                          │
│           Individual functions and methods                  │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 Test Environment Requirements

| Environment | Purpose | Data Strategy |
|------------|---------|---------------|
| Local Dev | Developer testing | In-memory/Local DB |
| CI/CD | Automated testing | Docker containers with seeded data |
| Staging | Pre-production validation | Anonymized production-like data |
| Production | Smoke tests | Read-only operations |

### 2.3 Test Data Management
- **Seeded Data**: Standard test scenarios
- **Generated Data**: Faker-based realistic data
- **Snapshot Testing**: Database state verification
- **Cleanup Strategy**: Transaction rollback after tests

---

## 3. Functional Integration Tests

### 3.1 Multi-Tenancy Module

#### 3.1.1 Tenant Lifecycle Flow
**Test ID**: INT-TENANT-001

**Operation Flow**:
```
1. Create Tenant → tenants table INSERT
2. Create Store (linked to Tenant) → stores table INSERT
3. Verify tenant_id foreign key constraints
4. Update Store settings → stores table UPDATE
5. Soft-delete Store → status='deleted' UPDATE
6. Verify tenant data isolation (cannot access other tenant's data)
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Tenant created with UUID, status='active' |
| 2 | Store created with tenant_id FK reference |
| 3 | Foreign key constraint prevents orphaned stores |
| 4 | Settings updated, config_updated_at timestamp refreshed |
| 5 | Store status='deleted', not physically removed |
| 6 | Queries with tenant_id filter return only owned data |

**Database Operations**:
```sql
-- Step 1
INSERT INTO tenants (id, name, plan, status, created_at)
VALUES (:id, :name, 'free', 'active', NOW())
RETURNING id;

-- Step 2
INSERT INTO stores (tenant_id, domain, platform, status)
VALUES (:tenant_id, :domain, 'shopify', 'active')
RETURNING id;

-- Step 6 Verification
SELECT * FROM stores WHERE tenant_id = :tenant_id;
-- Should NOT return stores from other tenants
```

---

### 3.2 Event Processing Module

#### 3.2.1 Event Ingestion to Decision Flow
**Test ID**: INT-EVENT-001

**Operation Flow**:
```
1. Receive checkout_abandoned event via API
2. EventProcessor validates and transforms event
3. External customer_id mapped to internal UUID
4. Event stored in events table
5. AI Decision Engine triggered
6. Customer state updated in fatigue_state table
7. Decision logged in ai_decisions table
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Event accepted with 201 status |
| 2 | Event validated against schema |
| 3 | Customer lookup/creation successful |
| 4 | Event persisted with correct timestamps |
| 5 | Decision engine invoked within 500ms |
| 6 | Fatigue score updated atomically |
| 7 | Decision audit trail created |

**Database Operations**:
```sql
-- Step 4: Event Storage
INSERT INTO events (id, store_id, customer_id, event_type, payload, occurred_at, created_at)
VALUES (:id, :store_id, :customer_id, 'checkout_abandoned', :payload, :occurred_at, NOW());

-- Step 6: Fatigue State Update (Atomic)
INSERT INTO fatigue_state (store_id, customer_id, message_count, last_message_at, updated_at)
VALUES (:store_id, :customer_id, 1, NOW(), NOW())
ON CONFLICT (store_id, customer_id)
DO UPDATE SET 
    message_count = fatigue_state.message_count + 1,
    last_message_at = NOW(),
    updated_at = NOW();

-- Step 7: Decision Logging
INSERT INTO ai_decisions (id, store_id, customer_id, decision_type, context, created_at)
VALUES (:id, :store_id, :customer_id, 'send_message', :context, NOW());
```

#### 3.2.2 Event Deduplication Flow
**Test ID**: INT-EVENT-002

**Operation Flow**:
```
1. Submit same event with identical dedup_key within window
2. Database unique constraint violation
3. Event rejected with 409 Conflict
4. Original event unchanged
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | First event accepted |
| 2 | Duplicate detected via unique constraint |
| 3 | HTTP 409 returned with duplicate info |
| 4 | No duplicate data in database |

---

### 3.3 AI Decision Engine Module

#### 3.3.1 Decision Making Flow
**Test ID**: INT-AI-001

**Operation Flow**:
```
1. Customer behavior triggers decision context
2. ContextAssembler gathers customer data
3. AI Decision Engine evaluates:
   - Fatigue state (from fatigue_state table)
   - Customer value (from customer behavior)
   - Campaign eligibility
4. Decision persisted to ai_decisions table
5. If approved, message queued for delivery
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Context assembled within 200ms |
| 2 | All relevant customer data fetched |
| 3 | Decision logic applies business rules |
| 4 | Decision recorded with full context |
| 5 | Message created with pending status |

**Database Operations**:
```sql
-- Step 2: Context Assembly (Multi-table join)
SELECT 
    c.id as customer_id,
    c.email,
    c.marketing_consent,
    fs.message_count,
    fs.last_message_at,
    COALESCE(SUM(o.total_amount), 0) as lifetime_value
FROM customers c
LEFT JOIN fatigue_state fs ON c.id = fs.customer_id AND c.store_id = fs.store_id
LEFT JOIN orders o ON c.id = o.customer_id
WHERE c.id = :customer_id AND c.store_id = :store_id
GROUP BY c.id, c.email, c.marketing_consent, fs.message_count, fs.last_message_at;

-- Step 4: Decision Persistence
INSERT INTO ai_decisions (id, store_id, customer_id, decision_type, decision_result, context, confidence_score, created_at)
VALUES (:id, :store_id, :customer_id, 'cart_recovery', 'approved', :context, 0.85, NOW());
```

#### 3.3.2 Fatigue Management Flow
**Test ID**: INT-AI-002

**Operation Flow**:
```
1. Customer receives message
2. fatigue_state.message_count incremented
3. Next decision evaluates fatigue score
4. If exceeds threshold, decision = 'rejected'
5. Rejection reason logged
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Message delivered, delivery log created |
| 2 | Atomic increment of message_count |
| 3 | Fatigue score calculated correctly |
| 4 | Rejection when threshold exceeded |
| 5 | Audit trail shows rejection reason |

---

### 3.4 Campaign Management Module

#### 3.4.1 Campaign Execution Flow
**Test ID**: INT-CAMP-001

**Operation Flow**:
```
1. Campaign scheduled via scheduler API
2. Campaign stored in campaigns table
3. CampaignScheduler polls for pending campaigns
4. Eligible customers identified via query
5. Messages created for each customer
6. Campaign status updated to 'running'
7. Execution metrics tracked
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Campaign created with valid configuration |
| 2 | All campaign parameters persisted |
| 3 | Scheduler picks up campaign at scheduled time |
| 4 | Target audience query returns correct customers |
| 5 | Messages created with campaign_id FK |
| 6 | Status transition logged |
| 7 | Metrics aggregated correctly |

**Database Operations**:
```sql
-- Step 2: Campaign Creation
INSERT INTO campaigns (id, store_id, name, type, status, scheduled_at, config, created_at)
VALUES (:id, :store_id, :name, 'cart_abandonment', 'scheduled', :scheduled_at, :config, NOW());

-- Step 4: Customer Targeting
SELECT c.id, c.email, c.external_customer_id
FROM customers c
LEFT JOIN fatigue_state fs ON c.id = fs.customer_id AND c.store_id = fs.store_id
WHERE c.store_id = :store_id
  AND c.marketing_consent = true
  AND (fs.message_count IS NULL OR fs.message_count < :max_messages)
  AND c.id IN (
      SELECT DISTINCT customer_id FROM events 
      WHERE event_type = 'cart_abandoned' 
      AND occurred_at > NOW() - INTERVAL '24 hours'
  );

-- Step 5: Message Creation (Batch)
INSERT INTO messages (id, store_id, customer_id, campaign_id, content, status, created_at)
SELECT 
    gen_random_uuid(),
    :store_id,
    customer_id,
    :campaign_id,
    :content_template,
    'pending',
    NOW()
FROM targeted_customers;

-- Step 6: Status Update
UPDATE campaigns 
SET status = 'running', started_at = NOW(), updated_at = NOW()
WHERE id = :campaign_id;
```

#### 3.4.2 Campaign Cancellation Flow
**Test ID**: INT-CAMP-002

**Operation Flow**:
```
1. Cancel request received for running campaign
2. Transaction begins
3. Campaign status updated to 'cancelling'
4. All pending messages marked 'cancelled'
5. Campaign status updated to 'cancelled'
6. Transaction committed
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Cancel request validated |
| 2 | Transaction isolation ensures consistency |
| 3 | Intermediate status prevents race conditions |
| 4 | Only pending messages affected |
| 5 | Final status recorded |
| 6 | All-or-nothing commit |

---

### 3.5 A/B Testing (Experiment) Module

#### 3.5.1 Experiment Lifecycle Flow
**Test ID**: INT-EXP-001

**Operation Flow**:
```
1. Create experiment via API
2. Experiment stored in experiments table
3. Traffic allocation configured (control vs treatment)
4. Customer assignments tracked in experiment_participants
5. Events attributed to experiment variants
6. Daily stats aggregated
7. Experiment completion and analysis
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Experiment created with valid parameters |
| 2 | Auto-start sets status='running', start_date |
| 3 | Traffic split persisted (e.g., 50/50) |
| 4 | Customer-variant mapping maintained |
| 5 | Attribution links events to variants |
| 6 | Time-series data generated daily |
| 7 | Statistical significance calculated |

**Database Operations**:
```sql
-- Step 2: Experiment Creation
INSERT INTO experiments (
    id, store_id, name, status, target_event, 
    traffic_allocation, primary_metric, start_date, created_at
) VALUES (
    :id, :store_id, :name, 'running', 'purchase',
    50, 'revenue', NOW(), NOW()
);

-- Step 4: Participant Assignment
INSERT INTO experiment_participants (experiment_id, customer_id, variant, assigned_at)
VALUES (:experiment_id, :customer_id, 'treatment', NOW())
ON CONFLICT (experiment_id, customer_id) DO NOTHING;

-- Step 6: Daily Stats Aggregation
INSERT INTO experiment_daily_stats (
    experiment_id, date, variant, 
    participants, conversions, revenue
)
SELECT 
    :experiment_id,
    DATE(e.occurred_at),
    ep.variant,
    COUNT(DISTINCT ep.customer_id),
    COUNT(DISTINCT CASE WHEN e.event_type = 'purchase' THEN e.id END),
    COALESCE(SUM(CASE WHEN e.event_type = 'purchase' THEN (e.payload->>'amount')::numeric ELSE 0 END), 0)
FROM experiment_participants ep
LEFT JOIN events e ON ep.customer_id = e.customer_id
WHERE ep.experiment_id = :experiment_id
GROUP BY DATE(e.occurred_at), ep.variant;
```

---

### 3.6 Revenue Attribution Module

#### 3.6.1 Attribution Flow
**Test ID**: INT-ATTR-001

**Operation Flow**:
```
1. Message sent with tracking token
2. Customer clicks link (tracking event)
3. Customer completes purchase
4. Attribution service matches purchase to message
5. Revenue attribution record created
6. Analytics aggregated
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Tracking token generated and embedded |
| 2 | Click event recorded with token |
| 3 | Purchase event received with customer_id |
| 4 | Attribution window respected (e.g., 7 days) |
| 5 | Attribution record links message to order |
| 6 | Revenue metrics updated |

**Database Operations**:
```sql
-- Step 1: Tracking Token Generation
INSERT INTO tracking_tokens (id, message_id, token, created_at, expires_at)
VALUES (:id, :message_id, :token, NOW(), NOW() + INTERVAL '30 days');

-- Step 2: Click Tracking
INSERT INTO click_events (id, token, clicked_at, ip_address, user_agent)
VALUES (:id, :token, NOW(), :ip, :ua);

-- Step 4-5: Attribution Matching
INSERT INTO revenue_attributions (
    id, message_id, order_id, revenue_amount, 
    attribution_method, attribution_date, created_at
)
SELECT 
    gen_random_uuid(),
    m.id as message_id,
    o.id as order_id,
    o.total_amount as revenue_amount,
    'last_click' as attribution_method,
    NOW() as attribution_date,
    NOW() as created_at
FROM orders o
JOIN customers c ON o.customer_id = c.id
JOIN messages m ON c.id = m.customer_id
JOIN tracking_tokens tt ON m.id = tt.message_id
JOIN click_events ce ON tt.token = ce.token
WHERE o.customer_id = :customer_id
  AND o.created_at > m.sent_at
  AND o.created_at < m.sent_at + INTERVAL '7 days'
  AND ce.clicked_at > m.sent_at
ORDER BY ce.clicked_at DESC
LIMIT 1;
```

---

### 3.7 Billing Module

#### 3.7.1 Usage Tracking Flow
**Test ID**: INT-BILL-001

**Operation Flow**:
```
1. Billable event occurs (message sent, AI call)
2. Billing event recorded
3. Usage aggregated per store
4. Quota checked against plan limits
5. If exceeds quota, trigger upgrade notification
6. Monthly invoice generated
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Event triggers billing record |
| 2 | Billing event persisted with metadata |
| 3 | Aggregation query returns accurate totals |
| 4 | Quota comparison accurate |
| 5 | Notification triggered when >80% usage |
| 6 | Invoice calculations correct |

**Database Operations**:
```sql
-- Step 2: Billing Event Recording
INSERT INTO billing_events (
    id, store_id, event_type, quantity, 
    unit_cost, total_cost, metadata, created_at
) VALUES (
    :id, :store_id, 'message_sent', 1,
    0.01, 0.01, :metadata, NOW()
);

-- Step 3: Usage Aggregation
SELECT 
    store_id,
    DATE_TRUNC('month', created_at) as billing_period,
    SUM(CASE WHEN event_type = 'message_sent' THEN quantity ELSE 0 END) as messages_sent,
    SUM(CASE WHEN event_type = 'ai_generation' THEN quantity ELSE 0 END) as ai_calls,
    SUM(total_cost) as total_cost
FROM billing_events
WHERE store_id = :store_id
  AND created_at >= DATE_TRUNC('month', NOW())
GROUP BY store_id, DATE_TRUNC('month', created_at);

-- Step 4: Quota Check
SELECT 
    sbq.store_id,
    sbq.plan_id,
    sbq.message_quota,
    COALESCE(usage.messages_sent, 0) as messages_used,
    (COALESCE(usage.messages_sent, 0) / NULLIF(sbq.message_quota, 0) * 100) as usage_percent
FROM store_billing_quotas sbq
LEFT JOIN (
    SELECT store_id, SUM(quantity) as messages_sent
    FROM billing_events
    WHERE event_type = 'message_sent'
      AND created_at >= DATE_TRUNC('month', NOW())
    GROUP BY store_id
) usage ON sbq.store_id = usage.store_id
WHERE sbq.store_id = :store_id;
```

---

### 3.8 Email Delivery Module

#### 3.8.1 Email Send Flow
**Test ID**: INT-EMAIL-001

**Operation Flow**:
```
1. Message approved for sending
2. Template rendered with customer data
3. Email provider API called (Resend/AWS SES)
4. Delivery status tracked
5. Bounce/complaint webhooks processed
```

**Expectations**:
| Step | Expected Result |
|------|-----------------|
| 1 | Message status='approved' |
| 2 | Template personalization successful |
| 3 | Provider API returns message ID |
| 4 | Status updated to 'sent' with provider ID |
| 5 | Webhook updates delivery status |

---

## 4. Non-Functional Integration Tests

### 4.1 Performance Testing

#### 4.1.1 API Response Time Tests
**Test ID**: PERF-API-001

| Endpoint | Target P95 | Load |
|----------|-----------|------|
| POST /events | < 200ms | 1000 req/s |
| GET /stores/{id} | < 100ms | 500 req/s |
| POST /ai/decisions | < 500ms | 200 req/s |
| GET /analytics/* | < 300ms | 100 req/s |

**Test Flow**:
```
1. Warm-up: 60 seconds at 10% target load
2. Ramp-up: 120 seconds to 100% target load
3. Steady-state: 300 seconds at target load
4. Ramp-down: 60 seconds to 0
5. Measure P50, P95, P99 response times
```

**Expectations**:
- P95 response times below targets
- Error rate < 0.1%
- No memory leaks detected
- Database connection pool stable

#### 4.1.2 Database Query Performance
**Test ID**: PERF-DB-001

| Query Type | Target Time | Max Rows |
|------------|-------------|----------|
| Event insertion | < 10ms | 1 |
| Customer lookup | < 5ms | 1 |
| Analytics aggregation | < 100ms | 10K |
| Campaign targeting | < 200ms | 100K |

**Test Flow**:
```
1. Seed database with 1M events, 100K customers
2. Execute queries with EXPLAIN ANALYZE
3. Verify index usage
4. Check for sequential scans
5. Measure execution times
```

---

### 4.2 Load Testing

#### 4.2.1 Event Ingestion Load Test
**Test ID**: LOAD-EVENT-001

**Scenario**: Black Friday traffic simulation

**Test Flow**:
```
1. Simulate 10,000 events/second for 1 hour
2. Event mix: 70% browse, 20% cart, 10% purchase
3. Measure:
   - Event processing lag
   - Queue depth
   - Database write throughput
   - AI decision queue backlog
```

**Expectations**:
| Metric | Threshold |
|--------|-----------|
| Processing lag | < 5 seconds |
| Queue depth | < 10,000 events |
| DB write TPS | > 5,000 |
| Error rate | < 0.01% |

---

### 4.3 Stress Testing

#### 4.3.1 Database Connection Pool Stress
**Test ID**: STRESS-DB-001

**Test Flow**:
```
1. Configure connection pool: min=5, max=20
2. Simulate 100 concurrent requests
3. Monitor:
   - Connection wait time
   - Pool exhaustion events
   - Request timeouts
4. Gradually increase to 500 concurrent
```

**Expectations**:
- No connection leaks
- Graceful degradation under load
- Proper timeout handling
- Error messages informative

---

### 4.4 Security Testing

#### 4.4.1 Authentication & Authorization
**Test ID**: SEC-AUTH-001

**Test Flow**:
```
1. Access protected endpoint without token → 401
2. Access with invalid token → 401
3. Access with expired token → 401
4. Access with valid token but wrong tenant → 403
5. Access with valid token and correct tenant → 200
6. SQL injection attempt in parameters → sanitized/escaped
7. XSS attempt in payload → sanitized
```

**Expectations**:
| Test Case | Expected Result |
|-----------|-----------------|
| Missing token | HTTP 401 Unauthorized |
| Invalid token | HTTP 401 Unauthorized |
| Expired token | HTTP 401 Unauthorized |
| Cross-tenant access | HTTP 403 Forbidden |
| SQL injection | Query sanitized, no error |
| XSS payload | Content escaped |

#### 4.4.2 Data Isolation Verification
**Test ID**: SEC-ISO-001

**Test Flow**:
```
1. Create Tenant A with Store A
2. Create Tenant B with Store B
3. Add customers to both stores
4. Generate events for both stores
5. Query as Tenant A → only Store A data
6. Attempt to access Store B data with Store A token → 403
7. Verify no data leakage in responses
```

---

### 4.5 Reliability Testing

#### 4.5.1 Circuit Breaker Pattern
**Test ID**: REL-CB-001

**Test Flow**:
```
1. External service (email provider) healthy → requests pass
2. Simulate provider failure (5xx responses)
3. After threshold failures, circuit opens
4. Requests fail fast with 503
5. After timeout, circuit half-opens
6. Test request determines health
7. Circuit closes on success
```

**Expectations**:
| State | Behavior |
|-------|----------|
| Closed | Requests pass through |
| Open | Fast fail, no external calls |
| Half-Open | Limited test requests |

#### 4.5.2 Retry Logic
**Test ID**: REL-RETRY-001

**Test Flow**:
```
1. Database temporarily unavailable
2. Operation retries with exponential backoff
3. Max retries exceeded → error returned
4. Verify no duplicate data on retry
5. Verify idempotency keys work
```

---

## 5. Database Operation Flows

### 5.1 Transaction Integrity Patterns

#### 5.1.1 ACID Compliance Verification
**Test ID**: DB-ACID-001

**Atomicity Test**:
```python
# Begin transaction
try:
    insert_campaign()      # Success
    insert_messages()      # Success
    update_store_metrics() # Fail
    commit()               # Should not reach here
except:
    rollback()             # All changes reverted

# Verify: No partial data in any table
```

**Consistency Test**:
```sql
-- Foreign key constraint prevents orphaned records
INSERT INTO messages (store_id, customer_id) 
VALUES ('non-existent-store', 'customer-1');
-- Expected: FK violation error
```

**Isolation Test**:
```sql
-- Transaction 1
BEGIN;
UPDATE campaigns SET status = 'running' WHERE id = 1;
-- (Don't commit yet)

-- Transaction 2 (concurrent)
BEGIN;
SELECT status FROM campaigns WHERE id = 1; 
-- Should see old status (read committed) or wait (serializable)
```

**Durability Test**:
```
1. Commit transaction
2. Kill database connection
3. Reconnect
4. Verify data persisted
```

### 5.2 Concurrency Handling

#### 5.2.1 Race Condition Prevention
**Test ID**: DB-RACE-001

**Scenario**: Concurrent campaign updates
```
Thread 1: Read campaign (status='scheduled')
Thread 2: Read campaign (status='scheduled')
Thread 1: Update to 'running'
Thread 2: Update to 'cancelled'

Expected: One succeeds, other gets conflict error
Solution: Optimistic locking with version column
```

**Database Implementation**:
```sql
-- Optimistic Locking Pattern
UPDATE campaigns 
SET status = 'running', version = version + 1
WHERE id = :id AND version = :expected_version;

-- Check rows affected = 1, else conflict
```

### 5.3 Data Migration Testing

#### 5.3.1 Schema Migration Flow
**Test ID**: DB-MIGRATE-001

**Test Flow**:
```
1. Create database at version N
2. Insert test data
3. Run migration to version N+1
4. Verify:
   - Schema changes applied
   - Data preserved/transformed correctly
   - Rollback possible (if supported)
5. Run application tests against new schema
```

**Expectations**:
| Check | Expected Result |
|-------|-----------------|
| Migration duration | < 1 minute for < 1M rows |
| Data integrity | No data loss |
| Application compatibility | All tests pass |
| Rollback | Clean restoration (if applicable) |

---

## 6. Test Execution Plan

### 6.1 Test Schedule

| Phase | Duration | Tests |
|-------|----------|-------|
| Phase 1: Setup | Day 1 | Environment, data seeding |
| Phase 2: Functional | Days 2-5 | All functional test suites |
| Phase 3: Non-Functional | Days 6-8 | Performance, security, reliability |
| Phase 4: Regression | Day 9 | Full suite re-run |
| Phase 5: Reporting | Day 10 | Analysis, documentation |

### 6.2 CI/CD Integration

```yaml
# .github/workflows/integration-tests.yml
name: Integration Tests

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  integration-test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_PASSWORD: test
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    steps:
      - uses: actions/checkout@v3
      - name: Run Integration Tests
        run: |
          pytest tests/integration/ -v --cov=app
```

### 6.3 Test Data Setup

```python
# tests/integration/conftest.py
import pytest
from app.db import engine
from app.models import Base

@pytest.fixture(scope="session")
def db_engine():
    """Create test database engine"""
    return engine

@pytest.fixture(scope="function")
def db_session(db_engine):
    """Create isolated transaction for each test"""
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def seeded_store(db_session):
    """Create a store with test data"""
    store = create_test_store(db_session)
    create_test_customers(db_session, store.id, count=10)
    create_test_events(db_session, store.id, count=100)
    return store
```

---

## 7. Success Criteria & Reporting

### 7.1 Pass/Fail Criteria

| Category | Pass Criteria |
|----------|---------------|
| Functional | 100% of test cases pass |
| Performance | 95% of requests under target P95 |
| Security | All security tests pass, no vulnerabilities |
| Reliability | 99.9% uptime during test period |
| Data Integrity | Zero data corruption or loss |

### 7.2 Defect Severity Classification

| Severity | Definition | Example |
|----------|------------|---------|
| Critical | System unusable, data loss | Transaction rollback failure |
| High | Major feature broken | Campaign execution fails |
| Medium | Workaround available | Slow query performance |
| Low | Cosmetic issues | Log formatting |

### 7.3 Test Report Template

```markdown
## Integration Test Report
**Date**: [Date]
**Version**: [Version]
**Tester**: [Name]

### Summary
- Total Tests: [X]
- Passed: [X]
- Failed: [X]
- Skipped: [X]
- Pass Rate: [X]%

### Results by Category
| Category | Pass | Fail | Skip |
|----------|------|------|------|
| Functional | X | X | X |
| Performance | X | X | X |
| Security | X | X | X |

### Failed Tests
| ID | Description | Severity | Notes |
|----|-------------|----------|-------|
| INT-XXX | [Description] | [Severity] | [Notes] |

### Recommendations
1. [Recommendation 1]
2. [Recommendation 2]

### Sign-off
- [ ] QA Lead
- [ ] Tech Lead
- [ ] Product Owner
```

### 7.4 Continuous Monitoring

**Metrics to Track**:
- Test execution time trends
- Flaky test identification
- Code coverage trends
- Defect escape rate

---

## Appendix A: Test Case Mapping

| Feature | Test IDs | Priority |
|---------|----------|----------|
| Tenant Management | INT-TENANT-* | High |
| Event Processing | INT-EVENT-* | Critical |
| AI Decision Engine | INT-AI-* | Critical |
| Campaign Management | INT-CAMP-* | High |
| A/B Testing | INT-EXP-* | Medium |
| Revenue Attribution | INT-ATTR-* | High |
| Billing | INT-BILL-* | Medium |
| Email Delivery | INT-EMAIL-* | High |
| Performance | PERF-* | High |
| Security | SEC-* | Critical |

## Appendix B: Tools & Technologies

| Purpose | Tool |
|---------|------|
| Test Framework | pytest |
| API Testing | pytest-asyncio, HTTPX |
| Database Testing | pytest-postgresql |
| Load Testing | Locust / k6 |
| Security Testing | OWASP ZAP |
| Coverage | pytest-cov |
| Mocking | pytest-mock, responses |

## Appendix C: References

1. [ISTQB Integration Testing Guidelines](https://www.istqb.org/)
2. [FastAPI Testing Documentation](https://fastapi.tiangolo.com/tutorial/testing/)
3. [PostgreSQL Testing Best Practices](https://www.postgresql.org/docs/current/regress.html)
4. [OWASP Testing Guide](https://owasp.org/www-project-web-security-testing-guide/)

---

**Document Control**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-03-30 | AI Assistant | Initial draft |

