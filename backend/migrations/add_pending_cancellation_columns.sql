-- Migration: Add pending cancellation tracking columns to subscriptions table
-- These columns support tracking cancellation state while awaiting merchant approval in Shopify

ALTER TABLE subscriptions
ADD COLUMN IF NOT EXISTS pending_cancellation BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS pending_cancellation_created_at TIMESTAMP WITH TIME ZONE;

-- Add comments to columns
COMMENT ON COLUMN subscriptions.pending_cancellation IS 'True when a scheduled plan change cancellation is pending merchant approval in Shopify';
COMMENT ON COLUMN subscriptions.pending_cancellation_created_at IS 'When the cancellation was requested (used for tracking/timeout purposes)';

-- Create index for efficient lookup of pending cancellations
CREATE INDEX IF NOT EXISTS idx_subscriptions_pending_cancellation 
ON subscriptions(pending_cancellation) 
WHERE pending_cancellation = TRUE;
