-- Verify Billing Optimization Indexes
-- Run this in your PostgreSQL client to confirm indexes are working

-- 1. Check all indexes were created
SELECT 
    tablename, 
    indexname,
    indexdef
FROM pg_indexes 
WHERE schemaname = 'public' 
AND indexname LIKE 'idx_%'
AND (
    tablename = 'billing_events' 
    OR tablename = 'ai_decisions' 
    OR tablename = 'messages' 
    OR tablename = 'invoices'
)
ORDER BY tablename, indexname;

-- 2. Test index usage on billing_events
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT SUM(revenue_amount) 
FROM billing_events 
WHERE store_id = '00000000-0000-0000-0000-000000000000'
AND created_at >= '2024-01-01'
AND billing_status = 'charged';

-- 3. Test index usage on ai_decisions
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT * FROM ai_decisions 
WHERE store_id = '00000000-0000-0000-0000-000000000000'
AND created_at >= '2024-01-01'
ORDER BY created_at DESC 
LIMIT 50;

-- 4. Check materialized view
SELECT 
    schemaname, 
    matviewname,
    hasindexes,
    ispopulated
FROM pg_matviews 
WHERE schemaname = 'public';

-- 5. Check table statistics
SELECT 
    relname as table_name,
    n_live_tup as row_count,
    n_dead_tup as dead_rows,
    last_vacuum,
    last_autovacuum
FROM pg_stat_user_tables 
WHERE relname IN ('billing_events', 'ai_decisions', 'messages', 'invoices')
ORDER BY n_live_tup DESC;

-- 6. Check index usage statistics
SELECT 
    schemaname,
    relname as table_name,
    indexrelname as index_name,
    idx_scan as index_scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched
FROM pg_stat_user_indexes 
WHERE schemaname = 'public'
AND relname IN ('billing_events', 'ai_decisions', 'messages', 'invoices')
ORDER BY idx_scan DESC;
