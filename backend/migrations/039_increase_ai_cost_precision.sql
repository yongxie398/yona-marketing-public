-- Migration 039: Increase precision for AI cost columns from NUMERIC(10,2) to NUMERIC(10,4)
-- This prevents rounding loss when storing small per-message AI costs

ALTER TABLE store_billing_quotas ALTER COLUMN current_monthly_spent TYPE NUMERIC(10,4);
ALTER TABLE store_billing_summaries ALTER COLUMN ai_cost_incurred TYPE NUMERIC(10,4);
ALTER TABLE store_metrics_daily ALTER COLUMN ai_cost_incurred TYPE NUMERIC(10,4);
