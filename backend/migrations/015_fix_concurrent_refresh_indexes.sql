-- Migration: Add Unique Indexes for CONCURRENTLY Refresh
-- Created: 2026-04-27
-- Purpose: Fix "cannot refresh concurrently" error by adding required unique indexes

-- Fix store_revenue_analytics_daily (store_id + date + campaign_type is unique)
-- Using COALESCE to handle NULL campaign_type values
CREATE UNIQUE INDEX IF NOT EXISTS idx_store_revenue_analytics_unique
ON store_revenue_analytics_daily (store_id, date, COALESCE(campaign_type, ''));

-- Fix store_analytics_daily (grouped by store_id, date, so this combination is unique)
CREATE UNIQUE INDEX IF NOT EXISTS idx_store_analytics_daily_unique
ON store_analytics_daily (store_id, date);

-- Fix campaign_performance_daily (grouped by store_id, campaign_type, date, so this combination is unique)
CREATE UNIQUE INDEX IF NOT EXISTS idx_campaign_perf_daily_unique
ON campaign_performance_daily (store_id, campaign_type, date);
