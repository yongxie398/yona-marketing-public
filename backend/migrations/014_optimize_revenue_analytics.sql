-- Migration: Create Materialized View for Revenue Analytics
-- Created: 2026-04-20
-- Purpose: Pre-compute revenue analytics to eliminate 2.5s cold start

-- =====================================================
-- Materialized View: Store Revenue Analytics Daily
-- =====================================================
-- This view pre-computes daily revenue metrics to eliminate the need
-- for complex aggregations on every request.

CREATE MATERIALIZED VIEW IF NOT EXISTS store_revenue_analytics_daily AS
WITH daily_metrics AS (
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
    GROUP BY m.store_id, DATE(m.sent_at)
),
campaign_metrics AS (
    SELECT 
        m.store_id,
        DATE(ra.attributed_at) as date,
        ad.campaign_type,
        SUM(ra.attributed_amount) as campaign_revenue,
        COUNT(DISTINCT ra.order_id) as campaign_orders
    FROM messages m
    JOIN revenue_attributions ra ON m.id = ra.message_id
    JOIN ai_decisions ad ON m.decision_id = ad.id
    WHERE ra.attributed_at >= CURRENT_DATE - INTERVAL '90 days'
    GROUP BY m.store_id, DATE(ra.attributed_at), ad.campaign_type
),
order_metrics AS (
    SELECT 
        c.store_id,
        DATE(o.created_at) as date,
        COUNT(o.id) as total_orders,
        SUM(o.total_amount) as total_revenue
    FROM orders o
    JOIN customers c ON o.customer_id = c.id
    WHERE o.created_at >= CURRENT_DATE - INTERVAL '90 days'
    GROUP BY c.store_id, DATE(o.created_at)
)
SELECT 
    COALESCE(dm.store_id, cm.store_id, om.store_id) as store_id,
    COALESCE(dm.date, cm.date, om.date) as date,
    COALESCE(dm.messages_sent, 0) as messages_sent,
    COALESCE(dm.opens, 0) as opens,
    COALESCE(dm.clicks, 0) as clicks,
    COALESCE(dm.revenue_attributed, 0) as revenue_attributed,
    COALESCE(dm.attributed_orders, 0) as attributed_orders,
    COALESCE(om.total_orders, 0) as total_orders,
    COALESCE(om.total_revenue, 0) as total_revenue,
    COALESCE(om.total_revenue, 0) - COALESCE(dm.revenue_attributed, 0) as baseline_revenue,
    cm.campaign_type,
    COALESCE(cm.campaign_revenue, 0) as campaign_revenue,
    COALESCE(cm.campaign_orders, 0) as campaign_orders
FROM daily_metrics dm
FULL OUTER JOIN campaign_metrics cm ON dm.store_id = cm.store_id AND dm.date = cm.date
FULL OUTER JOIN order_metrics om ON COALESCE(dm.store_id, cm.store_id) = om.store_id 
    AND COALESCE(dm.date, cm.date) = om.date;

-- Create indexes on materialized view
CREATE INDEX IF NOT EXISTS idx_store_revenue_analytics_store_date 
ON store_revenue_analytics_daily (store_id, date);

CREATE INDEX IF NOT EXISTS idx_store_revenue_analytics_date 
ON store_revenue_analytics_daily (date);

-- Create index for campaign lookups
CREATE INDEX IF NOT EXISTS idx_store_revenue_analytics_campaign 
ON store_revenue_analytics_daily (store_id, date, campaign_type);

-- =====================================================
-- Function to Refresh Materialized View
-- =====================================================

CREATE OR REPLACE FUNCTION refresh_revenue_analytics_materialized_view()
RETURNS void AS $$
BEGIN
    -- Refresh concurrently to avoid locking
    REFRESH MATERIALIZED VIEW CONCURRENTLY store_revenue_analytics_daily;
END;
$$ LANGUAGE plpgsql;

-- =====================================================
-- Initial Data Load
-- =====================================================

REFRESH MATERIALIZED VIEW store_revenue_analytics_daily;

-- =====================================================
-- Verification Queries
-- =====================================================

-- Check row count:
-- SELECT COUNT(*) FROM store_revenue_analytics_daily;

-- Check sample data:
-- SELECT * FROM store_revenue_analytics_daily 
-- WHERE store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5' 
-- ORDER BY date DESC 
-- LIMIT 10;

-- Check materialized view size:
-- SELECT pg_size_pretty(pg_relation_size('store_revenue_analytics_daily'));
