-- Add partial unique index to prevent duplicate pending/processing campaigns
-- for the same store + customer + campaign_type combination.
-- This closes a race condition window where concurrent schedule_campaign calls
-- could both pass the application-level duplicate check before either inserts.

CREATE UNIQUE INDEX IF NOT EXISTS uq_campaign_execution_pending
ON campaign_execution (store_id, customer_id, campaign_type)
WHERE status IN ('pending', 'processing');
