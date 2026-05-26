# Database Schema Strict Alignment Report

## Overview
This document identifies discrepancies between current Pydantic models and the actual PRD database schema, and provides corrections for strict alignment.

## Identified Discrepancies

### 1. Email Delivery Logs Table
**Schema Reality:**
```sql
CREATE TABLE email_delivery_logs (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id        UUID REFERENCES messages(id) ON DELETE CASCADE,
    delivered         BOOLEAN DEFAULT FALSE,
    opened            BOOLEAN DEFAULT FALSE,
    clicked           BOOLEAN DEFAULT FALSE,
    unsubscribed      BOOLEAN DEFAULT FALSE
);
```

**Current Model Issues:**
- Uses timestamp fields (`delivery_time`, `open_time`, `click_time`) instead of boolean flags
- Missing `unsubscribed` field
- Wrong field names

### 2. Store Metrics Daily Table
**Schema Reality:**
```sql
CREATE TABLE store_metrics_daily (
    store_id           UUID REFERENCES stores(id) ON DELETE CASCADE,
    date               DATE,
    messages_sent      INTEGER DEFAULT 0,
    revenue_attributed NUMERIC(12,2) DEFAULT 0.00,
    PRIMARY KEY (store_id, date)
);
```

**Current Model Issues:**
- Uses `metric_date` instead of `date`
- Has wrong field names (`total_customers`, `active_customers`, etc.)
- Missing composite primary key structure

### 3. AI Generations Table
**Schema Reality:**
```sql
CREATE TABLE ai_generations (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id       UUID REFERENCES ai_decisions(id) ON DELETE CASCADE,
    model             VARCHAR(50),
    prompt            TEXT,
    generated_subject TEXT,
    generated_body    TEXT,
    latency_ms        INTEGER,
    created_at        TIMESTAMPTZ DEFAULT NOW()
);
```

**Current Model Issues:**
- Uses `store_id` and `customer_id` instead of `decision_id`
- Wrong field names (`generated_content` instead of `generated_subject`/`generated_body`)
- Missing `latency_ms` field

### 4. Billing Events Table
**Schema Reality:**
```sql
CREATE TABLE billing_events (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID REFERENCES tenants(id) ON DELETE CASCADE,
    store_id          UUID REFERENCES stores(id) ON DELETE CASCADE,
    revenue_amount    NUMERIC(12,2),
    fee_percentage    NUMERIC(5,2),
    billed_at         TIMESTAMPTZ DEFAULT NOW()
);
```

**Current Model Issues:**
- Uses `event_type` instead of specific revenue/fee fields
- Missing `store_id` foreign key
- Wrong field names

## Required Corrections

### ✅ Files to Update:
1. `backend/app/models/email_delivery.py` - Align with boolean flags
2. `backend/app/models/store_metrics.py` - Align with actual field names and composite key
3. `backend/app/models/ai_generation.py` - Align with decision_id reference
4. `backend/app/models/billing_event.py` - Align with revenue/fee structure

### ✅ Database Service Adjustments Needed:
- Update all CRUD methods to match corrected model structures
- Ensure foreign key relationships are properly handled
- Update composite key operations for `fatigue_state` and `store_metrics_daily`

## Priority: High
These discrepancies will cause runtime errors and data inconsistency if not corrected immediately.