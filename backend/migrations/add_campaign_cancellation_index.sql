-- Migration: Add index for campaign cancellation lookups
-- This optimizes the query to find pending campaigns for a customer

CREATE INDEX IF NOT EXISTS idx_campaign_execution_customer_store 
ON campaign_execution(customer_id, store_id, status, campaign_type)
WHERE status = 'pending';

COMMENT ON INDEX idx_campaign_execution_customer_store IS 
'Optimizes cancellation queries when higher-intent events occur';
