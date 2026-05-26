-- Migration: Add Performance Indexes for Billing Page
-- Created: 2026-04-09
-- Purpose: Optimize billing page load times

-- =============================================================================
-- Phase 1: Critical Indexes for billing_events table
-- =============================================================================

-- Index for monthly recovered revenue queries
-- Used by: BillingService.get_monthly_recovered_revenue()
CREATE INDEX IF NOT EXISTS idx_billing_events_store_created_status 
ON billing_events(store_id, created_at, billing_status);

-- Index for date-range queries on billing_events
-- Used by: AttributionService.get_attribution_summary()
CREATE INDEX IF NOT EXISTS idx_billing_events_store_created 
ON billing_events(store_id, created_at DESC);

-- Index for message_id lookups in billing_events
-- Used by: Activity feed queries
CREATE INDEX IF NOT EXISTS idx_billing_events_message_id 
ON billing_events(message_id, created_at);

-- =============================================================================
-- Phase 1: Indexes for ai_decisions table (Activity Feed)
-- =============================================================================

-- Primary index for activity feed queries
-- Used by: ActivityFeedService.get_recent_activity()
CREATE INDEX IF NOT EXISTS idx_ai_decisions_store_created 
ON ai_decisions(store_id, created_at DESC);

-- Composite index for filtered activity queries
-- Used by: ActivityFeedService with decision_type filter
CREATE INDEX IF NOT EXISTS idx_ai_decisions_store_created_type 
ON ai_decisions(store_id, created_at DESC, decision_type);

-- =============================================================================
-- Phase 1: Indexes for messages table
-- =============================================================================

-- Index for message lookups by decision_id
-- Used by: Activity feed JOIN queries
CREATE INDEX IF NOT EXISTS idx_messages_decision_id_status 
ON messages(decision_id, status, sent_at);

-- Index for store-based message queries
CREATE INDEX IF NOT EXISTS idx_messages_store_sent 
ON messages(store_id, sent_at DESC);

-- =============================================================================
-- Phase 1: Indexes for invoices table
-- =============================================================================

-- Index for invoice list queries
-- Used by: billing endpoint list_store_invoices()
CREATE INDEX IF NOT EXISTS idx_invoices_store_created 
ON invoices(store_id, created_at DESC);

-- Index for invoice status filtering
CREATE INDEX IF NOT EXISTS idx_invoices_store_status 
ON invoices(store_id, status, created_at DESC);

-- =============================================================================
-- Phase 2: Materialized View for Billing Dashboard
-- =============================================================================

-- Drop existing materialized view if exists
DROP MATERIALIZED VIEW IF EXISTS billing_dashboard_summary;

-- Create materialized view for fast billing dashboard queries
CREATE MATERIALIZED VIEW billing_dashboard_summary AS
SELECT 
    store_id,
    DATE_TRUNC('month', created_at) as month,
    COUNT(*) as total_orders,
    SUM(revenue_amount) as total_revenue,
    SUM(calculated_fee) as total_fees,
    AVG(fee_percentage) as avg_fee_percentage,
    COUNT(CASE WHEN billing_status = 'first_month_free' THEN 1 END) as free_tier_orders
FROM billing_events
GROUP BY store_id, DATE_TRUNC('month', created_at);

-- Create unique index on materialized view for concurrent refresh
CREATE UNIQUE INDEX idx_billing_summary_store_month 
ON billing_dashboard_summary(store_id, month);

-- Create index for fast lookups
CREATE INDEX idx_billing_summary_month 
ON billing_dashboard_summary(month);

-- =============================================================================
-- Phase 2: Function to refresh materialized view
-- =============================================================================

CREATE OR REPLACE FUNCTION refresh_billing_summary()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY billing_dashboard_summary;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- Phase 2: Denormalized columns for ai_decisions (optional, for future use)
-- These columns can be added when implementing the optimized activity feed
-- =============================================================================

-- Add denormalized columns to ai_decisions for faster queries
-- Note: These are nullable and will be populated by application code
ALTER TABLE ai_decisions 
    ADD COLUMN IF NOT EXISTS customer_email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS customer_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS revenue_amount DECIMAL(10,2),
    ADD COLUMN IF NOT EXISTS message_status VARCHAR(50);

-- Index for denormalized queries
CREATE INDEX IF NOT EXISTS idx_ai_decisions_store_created_denorm 
ON ai_decisions(store_id, created_at DESC) 
WHERE customer_email IS NOT NULL;

-- =============================================================================
-- Verification: Check indexes were created
-- =============================================================================

-- Uncomment to verify indexes
/*
SELECT 
    tablename, 
    indexname, 
    indexdef
FROM pg_indexes
WHERE schemaname = 'public'
AND tablename IN ('billing_events', 'ai_decisions', 'messages', 'invoices')
ORDER BY tablename, indexname;
*/

-- =============================================================================
-- Notes:
-- =============================================================================
-- 1. Run this migration during low-traffic period
-- 2. Index creation may take time on large tables
-- 3. Materialized view needs periodic refresh (recommend: every hour)
-- 4. Use SELECT refresh_billing_summary() to refresh the view
-- =============================================================================
