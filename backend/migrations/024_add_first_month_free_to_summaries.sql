-- Migration: 024_add_first_month_free_to_summaries.sql
-- Date: 2026-04-28
-- Description: Add first_month_free_active column to store_billing_summaries to explicitly
--              track when a store is in the first month free period, separate from free_tier.
-- Fixes: GAP-6 — free_tier_remaining shows $200 while first month free is active, causing confusion

-- Step 1: Add column
ALTER TABLE store_billing_summaries
ADD COLUMN IF NOT EXISTS first_month_free_active BOOLEAN DEFAULT FALSE;

-- Step 2: Backfill existing summaries based on subscription data
-- A summary has first_month_free_active = TRUE if:
--   - The subscription's plan has first_month_free = TRUE
--   - The subscription's original_subscription_started_at is within 30 days of the summary's billing_period_start
UPDATE store_billing_summaries sbs
SET first_month_free_active = TRUE
FROM subscriptions s
JOIN plans p ON p.id = s.plan_id
WHERE sbs.store_id = s.store_id
AND p.first_month_free = TRUE
AND s.original_subscription_started_at IS NOT NULL
AND sbs.billing_period_start <= s.original_subscription_started_at + INTERVAL '30 days'
AND sbs.billing_period_end > s.original_subscription_started_at;

-- Step 3: When first_month_free is active, free_tier_remaining should be 0
-- (first month free means ALL revenue is free, not just the $200 tier)
UPDATE store_billing_summaries
SET free_tier_remaining = 0
WHERE first_month_free_active = TRUE
AND free_tier_remaining > 0;

-- Verification
-- SELECT id, store_id, billing_period_start, first_month_free_active, free_tier_remaining, billable_revenue
-- FROM store_billing_summaries
-- WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
-- ORDER BY billing_period_start;
