-- Migration: Add plan change scheduling columns to subscriptions table
-- These columns support scheduled plan upgrades/downgrades

ALTER TABLE subscriptions
ADD COLUMN IF NOT EXISTS scheduled_plan_id UUID,
ADD COLUMN IF NOT EXISTS scheduled_change_date TIMESTAMP WITH TIME ZONE;

-- Add comment to columns
COMMENT ON COLUMN subscriptions.scheduled_plan_id IS 'Plan to change to (for scheduled upgrades/downgrades)';
COMMENT ON COLUMN subscriptions.scheduled_change_date IS 'When to apply the scheduled plan change';
