-- Migration: 021_fix_billing_events_timezone.sql
-- Date: 2026-04-28
-- Description: Fix billing_events.created_at and billed_at to use timestamp with time zone
-- Fixes: GAP-7 — billing_events timestamp columns are without timezone while all other
--         billing tables use timestamp with time zone

-- Step 0: Drop materialized view that depends on billing_events.created_at
DROP MATERIALIZED VIEW IF EXISTS billing_dashboard_summary;

-- Step 1: Fix created_at column
ALTER TABLE billing_events 
ALTER COLUMN created_at TYPE timestamp with time zone
USING created_at AT TIME ZONE 'UTC';

-- Step 2: Fix billed_at column (also needs timezone)
ALTER TABLE billing_events 
ALTER COLUMN billed_at TYPE timestamp with time zone
USING billed_at AT TIME ZONE 'UTC';

-- Step 3: Fix last_retry_at column (also a timestamp that should have timezone)
ALTER TABLE billing_events 
ALTER COLUMN last_retry_at TYPE timestamp with time zone
USING last_retry_at AT TIME ZONE 'UTC';

-- Step 4: Recreate materialized view with updated column types
CREATE MATERIALIZED VIEW billing_dashboard_summary AS
SELECT 
    store_id,
    DATE_TRUNC('month', created_at) as month,
    COUNT(*) as total_orders,
    SUM(revenue_amount) as total_revenue,
    SUM(calculated_fee) as total_fees,
    AVG(fee_percentage) as avg_fee_percentage,
    COUNT(CASE WHEN billing_status = 'first_month_free' THEN 1 END) as free_tier_orders
FROM billing_events
GROUP BY store_id, DATE_TRUNC('month', created_at);

CREATE UNIQUE INDEX idx_billing_summary_store_month 
ON billing_dashboard_summary(store_id, month);

CREATE INDEX idx_billing_summary_month 
ON billing_dashboard_summary(month);

-- Verification
-- SELECT column_name, data_type FROM information_schema.columns 
-- WHERE table_name = 'billing_events' AND column_name IN ('created_at', 'billed_at', 'last_retry_at');
