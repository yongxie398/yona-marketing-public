-- Migration: Add billing retry columns to billing_events table
-- This migration adds columns needed for the billing retry mechanism

-- Add retry_count column to track number of retry attempts
ALTER TABLE billing_events
ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0;

-- Add last_retry_at column to track when the last retry occurred
ALTER TABLE billing_events
ADD COLUMN IF NOT EXISTS last_retry_at TIMESTAMP WITH TIME ZONE;

-- Add shopify_usage_charge_id column to track the Shopify usage charge ID
ALTER TABLE billing_events
ADD COLUMN IF NOT EXISTS shopify_usage_charge_id VARCHAR(255);

-- Create index for efficient querying of failed events due for retry
CREATE INDEX IF NOT EXISTS idx_billing_events_retry
ON billing_events (billing_status, retry_count, last_retry_at)
WHERE billing_status = 'failed';

-- Create index for shopify_usage_charge_id lookups
CREATE INDEX IF NOT EXISTS idx_billing_events_shopify_charge
ON billing_events (shopify_usage_charge_id)
WHERE shopify_usage_charge_id IS NOT NULL;

-- Add comment to document the columns
COMMENT ON COLUMN billing_events.retry_count IS 'Number of retry attempts for failed billing';
COMMENT ON COLUMN billing_events.last_retry_at IS 'Timestamp of the last retry attempt';
COMMENT ON COLUMN billing_events.shopify_usage_charge_id IS 'Shopify usage charge ID when billing is successful';
