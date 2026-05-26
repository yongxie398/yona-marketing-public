-- Migration: Add pending downgrade tracking columns to subscriptions table
-- These columns support tracking downgrade state while awaiting merchant approval in Shopify

ALTER TABLE subscriptions
ADD COLUMN IF NOT EXISTS pending_downgrade BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS pending_downgrade_plan_id UUID,
ADD COLUMN IF NOT EXISTS pending_downgrade_created_at TIMESTAMP WITH TIME ZONE;

-- Add comments to columns
COMMENT ON COLUMN subscriptions.pending_downgrade IS 'True when a plan downgrade is pending merchant approval in Shopify';
COMMENT ON COLUMN subscriptions.pending_downgrade_plan_id IS 'The plan ID to downgrade to (set when downgrade is pending approval)';
COMMENT ON COLUMN subscriptions.pending_downgrade_created_at IS 'When the downgrade was requested (used for tracking/timeout purposes)';

-- Create index for efficient lookup of pending downgrades
CREATE INDEX IF NOT EXISTS idx_subscriptions_pending_downgrade 
ON subscriptions(pending_downgrade) 
WHERE pending_downgrade = TRUE;
