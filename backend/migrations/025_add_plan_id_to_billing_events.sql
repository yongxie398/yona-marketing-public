-- Migration: 025_add_plan_id_to_billing_events.sql
-- Date: 2026-04-28
-- Description: Add plan_id FK column to billing_events for proper plan tracking
-- Fixes: GAP-3 — billing_events.plan_type is a denormalized string that can drift from actual plan

-- Step 1: Add plan_id column
ALTER TABLE billing_events
ADD COLUMN IF NOT EXISTS plan_id UUID REFERENCES plans(id);

-- Step 2: Backfill plan_id from subscription history
-- For each billing event, find the subscription's plan at the time of the event
-- Since we don't have plan change history, use the current subscription plan as best effort
UPDATE billing_events be
SET plan_id = s.plan_id
FROM subscriptions s
WHERE be.store_id = s.store_id
AND be.plan_id IS NULL;

-- Step 3: Create index for plan_id lookups
CREATE INDEX IF NOT EXISTS idx_billing_events_plan_id ON billing_events(plan_id)
WHERE plan_id IS NOT NULL;

-- Verification
-- SELECT be.id, be.plan_type, be.plan_id, p.slug, p.revenue_share_percentage
-- FROM billing_events be
-- LEFT JOIN plans p ON p.id = be.plan_id
-- LIMIT 10;
