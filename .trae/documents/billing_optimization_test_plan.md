# Billing Optimization Test Plan

## Objective
Test the billing page performance optimizations using the development database with real data (no mocking).

## Test Environment
- **Database**: PostgreSQL (intelligent_sales_marketing)
- **Backend**: FastAPI server
- **Test Method**: Direct API endpoint testing with timing measurements

## Pre-Test Setup

### 1. Verify Database Connection
```bash
# Ensure database is accessible
psql -U postgres -d intelligent_sales_marketing -c "SELECT COUNT(*) FROM stores;"
```

### 2. Check Test Data Availability
```sql
-- Verify we have test data
SELECT 
    (SELECT COUNT(*) FROM stores) as store_count,
    (SELECT COUNT(*) FROM subscriptions) as subscription_count,
    (SELECT COUNT(*) FROM billing_events) as billing_events_count,
    (SELECT COUNT(*) FROM ai_decisions) as ai_decisions_count,
    (SELECT COUNT(*) FROM invoices) as invoice_count;
```

### 3. Start Backend Server
```bash
cd e:\workspaces\ai_revenue_agent\yona-marketing\backend
python -m uvicorn app.main:app --reload --port 8000
```

## Test Cases

### Test 1: Dashboard Endpoint Performance
**Endpoint**: `GET /api/v1/billing/stores/{store_id}/dashboard`

**Steps**:
1. Get a valid store_id from the database
2. Call the dashboard endpoint 10 times
3. Measure response time for each call
4. Calculate average, min, max response times

**Expected Results**:
- Average response time: <500ms
- No errors
- Returns correct data structure

**Command**:
```bash
curl -w "\nTime: %{time_total}s\n" http://localhost:8000/api/v1/billing/stores/{store_id}/dashboard
```

### Test 2: Unified Dashboard Endpoint
**Endpoint**: `GET /api/v1/billing/stores/{store_id}/dashboard-unified`

**Steps**:
1. Call the unified endpoint 10 times
2. Measure response time for each call
3. Verify all required fields are present:
   - plan (name, slug, price_monthly, revenue_share_percentage)
   - subscription (id, status, current_period_start, current_period_end)
   - metrics (recovered_revenue, billable_revenue, estimated_fee)
   - activities (array with id, type, description, timestamp)
   - invoice_summary (invoice_count, total_invoiced, total_paid)
   - first_month_free (active, days_remaining)

**