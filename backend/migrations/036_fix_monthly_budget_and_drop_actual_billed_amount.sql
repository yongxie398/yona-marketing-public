-- Migration 036: Fix monthly_budget default and drop actual_billed_amount
--
-- Issue 1: store_billing_quotas.monthly_budget was hardcoded to 10.00
-- instead of reading from plans.ai_budget_monthly (7.50).
-- This migration fixes existing data and the column default.
--
-- Issue 3: subscriptions.actual_billed_amount was never populated
-- in production and is referenced by dead code. Drop the column.

BEGIN;

-- Issue 1: Fix monthly_budget default and existing data
ALTER TABLE store_billing_quotas ALTER COLUMN monthly_budget SET DEFAULT 7.50;

UPDATE store_billing_quotas
SET monthly_budget = 7.50
WHERE monthly_budget = 10.00;

-- Issue 3: Drop unused actual_billed_amount column
ALTER TABLE subscriptions DROP COLUMN IF EXISTS actual_billed_amount;

COMMIT;
