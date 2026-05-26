-- Rollback Migration: Billing and Click Tracking Schema
-- Date: 2026-02-20
-- Description: Removes tables and columns added for billing, subscriptions, and click tracking
-- WARNING: This will DELETE all billing data

-- ============================================================================
-- ROLLBACK - Drop new tables
-- ============================================================================

DROP TABLE IF EXISTS platform_safety_settings;
DROP TABLE IF EXISTS store_billing_summaries;
DROP TABLE IF EXISTS usage_records;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS invoices;
DROP TABLE IF EXISTS subscriptions;
DROP TABLE IF EXISTS plans;

-- ============================================================================
-- ROLLBACK - Remove columns from billing_events
-- ============================================================================

ALTER TABLE billing_events 
DROP COLUMN IF EXISTS order_id,
DROP COLUMN IF EXISTS message_id,
DROP COLUMN IF EXISTS calculated_fee,
DROP COLUMN IF EXISTS plan_type,
DROP COLUMN IF EXISTS attribution_window_days,
DROP COLUMN IF EXISTS billing_status;

-- ============================================================================
-- ROLLBACK - Remove columns from messages
-- ============================================================================

ALTER TABLE messages 
DROP COLUMN IF EXISTS opened_at,
DROP COLUMN IF EXISTS clicked_at;

-- ============================================================================
-- ROLLBACK - Drop indexes
-- ============================================================================

DROP INDEX IF EXISTS idx_messages_clicked_at;
DROP INDEX IF EXISTS idx_messages_customer_clicked;
DROP INDEX IF EXISTS idx_events_type;
DROP INDEX IF EXISTS idx_events_type_occurred;

-- ============================================================================
-- ROLLBACK COMPLETE
-- ============================================================================
