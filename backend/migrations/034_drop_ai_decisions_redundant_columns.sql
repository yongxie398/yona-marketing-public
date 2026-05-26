-- Migration: Drop redundant message_status and revenue_amount columns from ai_decisions
-- These columns are denormalized mirrors of data that exists authoritatively elsewhere:
--   message_status -> messages.status (authoritative, updated by webhooks)
--   revenue_amount -> billing_events.revenue_amount (authoritative, used for billing)
-- No production code reads from ai_decisions.message_status or ai_decisions.revenue_amount

DROP INDEX IF EXISTS idx_ai_decisions_message_status;
ALTER TABLE ai_decisions DROP COLUMN IF EXISTS message_status;
ALTER TABLE ai_decisions DROP COLUMN IF EXISTS revenue_amount;
