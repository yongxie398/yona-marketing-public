-- Migration: 026_fix_original_subscription_started_at.sql
-- Date: 2026-04-28
-- Description: Fix original_subscription_started_at values that were incorrectly backfilled
--              using MIN(current_period_start) instead of created_at
-- Fixes: GAP-6 — original_subscription_started_at (Apr 15) doesn't match created_at (Apr 11)

-- Step 1: Fix subscriptions where original_subscription_started_at is later than created_at
-- This indicates the backfill used current_period_start which was already modified
UPDATE subscriptions
SET original_subscription_started_at = created_at
WHERE original_subscription_started_at IS NOT NULL
AND original_subscription_started_at > created_at;

-- Step 2: Set original_subscription_started_at for any subscriptions where it's still NULL
UPDATE subscriptions
SET original_subscription_started_at = created_at
WHERE original_subscription_started_at IS NULL;

-- Verification
-- SELECT id, store_id, original_subscription_started_at, created_at,
--        CASE WHEN original_subscription_started_at > created_at THEN 'STILL_WRONG' ELSE 'OK' END as check
-- FROM subscriptions;
