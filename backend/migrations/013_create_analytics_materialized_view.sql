-- Migration: Create Materialized View for Analytics
-- Created: 2026-04-20
-- Purpose: Pre-aggregate analytics data for faster dashboard queries

-- =====================================================
-- Materialized View: Store Analytics Daily
-- =====================================================
-- This view pre-aggregates daily metrics to eliminate expensive
-- JOINs and aggregations at query time for analytics endpoints.

CREATE MATERIALIZED VIEW IF NOT EXISTS store_analytics_daily AS
SELECT 
    m.store_id,
    DATE(m.sent_at) as date,
    COUNT(*) as messages_sent,
    COUNT(DISTINCT CASE WHEN m.status = 'opened' THEN m.id END) as opens,
    COUNT(DISTINCT CASE WHEN m.status = 'clicked' THEN m.id END) as clicks,
    COALESCE(SUM(ra.attributed_amount), 0) as revenue_attributed,
    COUNT(DISTINCT ra.order_id) as attributed_orders
FROM messages m
LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
WHERE m.sent_at >= CURRENT_DATE - INTERVAL '90 days'
GROUP BY m.store_id, DATE(m.sent_at);

-- Create index on materialized view for fast lookups
CREATE INDEX IF NOT EXISTS idx_store_analytics_daily_store_date 
ON store_analytics_daily (store_id, date);

-- Create index for date range queries
CREATE INDEX IF NOT EXISTS idx_store_analytics_daily_date 
ON store_analytics_daily (date);

-- =====================================================
-- Materialized View: Campaign Performance Daily
-- =====================================================
-- Pre-aggregates campaign performance metrics

CREATE MATERIALIZED VIEW IF NOT EXISTS campaign_performance_daily AS
SELECT 
    m.store_id,
    COALESCE(ad.campaign_type, 'default') as campaign_type,
    DATE(m.sent_at) as date,
    COUNT(*) as emails_sent,
    COUNT(DISTINCT ra.order_id) as conversions,
    COALESCE(SUM(ra.attributed_amount), 0) as revenue_generated,
    COUNT(DISTINCT CASE WHEN m.status = 'opened' THEN m.id END) as email_opens,
    COUNT(DISTINCT CASE WHEN m.status = 'clicked' THEN m.id END) as email_clicks
FROM messages m
LEFT JOIN ai_decisions ad ON m.decision_id = ad.id
LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
WHERE m.sent_at >= CURRENT_DATE - INTERVAL '90 days'
GROUP BY m.store_id, COALESCE(ad.campaign_type, 'default'), DATE(m.sent_at);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_campaign_perf_daily_store_date 
ON campaign_performance_daily (store_id, date);

CREATE INDEX IF NOT EXISTS idx_campaign_perf_daily_campaign 
ON campaign_performance_daily (store_id, campaign_type, date);

-- =====================================================
-- Function to Refresh Materialized Views
-- =====================================================

CREATE OR REPLACE FUNCTION refresh_analytics_materialized_views()
RETURNS void AS $$
BEGIN
    -- Refresh concurrently to avoid locking
    REFRESH MATERIALIZED VIEW CONCURRENTLY store_analytics_daily;
    REFRESH MATERIALIZED VIEW CONCURRENTLY campaign_performance_daily;
END;
$$ LANGUAGE plpgsql;

-- =====================================================
-- Grant Permissions (if using Supabase)
-- =====================================================

-- Grant select on materialized views to authenticated users
GRANT SELECT ON store_analytics_daily TO authenticated;
GRANT SELECT ON campaign_performance_daily TO authenticated;

-- =====================================================
-- Initial Data Load
-- =====================================================

-- Populate the materialized views with existing data
REFRESH MATERIALIZED VIEW store_analytics_daily;
REFRESH MATERIALIZED VIEW campaign_performance_daily;

-- =====================================================
-- Verification Queries
-- =====================================================

-- Check materialized view sizes:
-- SELECT 
--     schemaname,
--     matviewname,
--     pg_size_pretty(pg_relation_size(schemaname || '.' || matviewname)) as size
-- FROM pg_matviews 
-- WHERE matviewname IN ('store_analytics_daily', 'campaign_performance_daily');

-- Check row counts:
-- SELECT 'store_analytics_daily' as view_name, COUNT(*) as row_count FROM store_analytics_daily
-- UNION ALL
-- SELECT 'campaign_performance_daily' as view_name, COUNT(*) as row_count FROM campaign_performance_daily;

-- Sample query using materialized view:
-- SELECT 
--     store_id,
--     SUM(messages_sent) as total_messages,
--     SUM(revenue_attributed) as total_revenue
-- FROM store_analytics_daily
-- WHERE date >= CURRENT_DATE - INTERVAL '7 days'
-- GROUP BY store_id;
