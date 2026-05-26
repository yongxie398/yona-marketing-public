-- Migration: Fix Materialized View for CONCURRENTLY Refresh
-- Created: 2026-04-27
-- Purpose: Add unique identifier to store_revenue_analytics_daily for concurrent refresh

-- Step 1: Drop the existing materialized view
DROP MATERIALIZED VIEW IF EXISTS store_revenue_analytics_daily;

-- Step 2: Recreate the materialized view with a unique row identifier
CREATE MATERIALIZED VIEW store_revenue_analytics_daily AS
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
    -- Generate a unique ID for each row using row_number()
    ROW_NUMBER() OVER (ORDER BY 
        COALESCE(dm.store_id, cm.store_id, om.store_id), 
        COALESCE(dm.date, cm.date, om.date),
        COALESCE(cm.campaign_type, '')
    ) as id,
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

-- Step 3: Create the unique index required for CONCURRENTLY refresh
CREATE UNIQUE INDEX idx_store_revenue_analytics_unique ON store_revenue_analytics_daily (id);

-- Step 4: Recreate other indexes
CREATE INDEX IF NOT EXISTS idx_store_revenue_analytics_store_date 
ON store_revenue_analytics_daily (store_id, date);

CREATE INDEX IF NOT EXISTS idx_store_revenue_analytics_date 
ON store_revenue_analytics_daily (date);

CREATE INDEX IF NOT EXISTS idx_store_revenue_analytics_campaign 
ON store_revenue_analytics_daily (store_id, date, campaign_type);

-- Step 5: Update the refresh function
CREATE OR REPLACE FUNCTION refresh_revenue_analytics_materialized_view()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY store_revenue_analytics_daily;
END;
$$ LANGUAGE plpgsql;
