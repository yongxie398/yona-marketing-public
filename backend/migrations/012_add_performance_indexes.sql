-- Migration: Add Performance Indexes for Slow Queries
-- Created: 2026-04-20
-- Purpose: Optimize slow endpoints identified in performance monitoring

-- =====================================================
-- Phase 1: Critical Indexes for Analytics Endpoints
-- =====================================================

-- Index for revenue_attributions JOIN messages queries
-- Used by: get_store_revenue_analytics, get_campaign_performance
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_revenue_attr_message_at 
ON revenue_attributions (message_id, attributed_at);

-- Covering index for revenue_attributions with message_id
-- Used by: analytics endpoints joining with messages table
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_revenue_attr_message_at_covering 
ON revenue_attributions (message_id, attributed_at) 
INCLUDE (attributed_amount, order_id);

-- =====================================================
-- Phase 2: Indexes for Messages Table
-- =====================================================

-- Covering index for messages analytics
-- Used by: get_performance_chart, get_store_metrics
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_messages_store_sent_at_covering 
ON messages (store_id, sent_at) 
INCLUDE (id, status, decision_id, customer_id);

-- Index for decision_id lookups (activity feed)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_messages_decision_id 
ON messages (decision_id) 
INCLUDE (customer_id, status, store_id);

-- =====================================================
-- Phase 3: Indexes for Activity Feed
-- =====================================================

-- Covering index for billing_events (activity feed JOINs)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_billing_events_message_id_covering 
ON billing_events (message_id) 
INCLUDE (revenue_amount, created_at, store_id);

-- Covering index for ai_decisions (activity feed)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_ai_decisions_store_created_type_covering 
ON ai_decisions (store_id, created_at DESC, decision_type) 
INCLUDE (campaign_type, decision_reason);

-- =====================================================
-- Phase 4: Indexes for Store Lookups
-- =====================================================

-- Covering index for stores domain lookup
-- Used by: get_store_by_domain, first-sale endpoints
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_stores_domain_covering 
ON stores (domain) 
INCLUDE (id, tenant_id, status, first_sale_recovered, first_sale_amount, 
         first_sale_customer_name, first_sale_recovery_time, first_sale_campaign,
         first_sale_recovered_at, first_sale_celebration_shown, installed_at,
         paused, onboarding_complete, onboarding_step);

-- Index for myshopify_domain lookups
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_stores_myshopify_domain 
ON stores (myshopify_domain);

-- =====================================================
-- Phase 5: Additional Performance Indexes
-- =====================================================

-- Index for billing_events store lookups
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_billing_events_store_created 
ON billing_events (store_id, created_at DESC);

-- Index for customers store lookups
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_customers_store_id 
ON customers (store_id);

-- Index for events store lookups  
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_events_store_created 
ON events (store_id, created_at DESC);

-- Index for orders store lookups
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_store_created 
ON orders (store_id, created_at DESC);

-- =====================================================
-- Verification Queries (run after migration)
-- =====================================================

-- Check indexes were created:
-- SELECT indexname, indexdef 
-- FROM pg_indexes 
-- WHERE tablename IN ('revenue_attributions', 'messages', 'ai_decisions', 'stores', 'billing_events')
-- ORDER BY tablename, indexname;

-- Check index sizes:
-- SELECT 
--     schemaname,
--     tablename,
--     indexname,
--     pg_size_pretty(pg_relation_size(indexrelid)) as index_size
-- FROM pg_stat_user_indexes 
-- WHERE tablename IN ('revenue_attributions', 'messages', 'ai_decisions', 'stores', 'billing_events')
-- ORDER BY pg_relation_size(indexrelid) DESC;
