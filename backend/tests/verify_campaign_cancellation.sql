-- Campaign Cancellation Verification Queries
-- Run these queries to manually verify the campaign cancellation implementation

-- =====================================================
-- QUERY 1: Check all campaigns for a specific customer
-- =====================================================
-- Replace :customer_id with actual UUID

SELECT 
    ce.id,
    ce.campaign_type,
    ce.status,
    ce.scheduled_at,
    ce.error_message,
    ce.created_at,
    ce.updated_at,
    (ce.updated_at - ce.created_at) as time_to_cancel
FROM campaign_execution ce
WHERE ce.customer_id = :customer_id
ORDER BY ce.created_at DESC;


-- =====================================================
-- QUERY 2: Count campaigns by type and status
-- =====================================================

SELECT 
    ce.campaign_type,
    ce.status,
    COUNT(*) as count
FROM campaign_execution ce
WHERE ce.customer_id = :customer_id
GROUP BY ce.campaign_type, ce.status
ORDER BY ce.campaign_type, ce.status;


-- =====================================================
-- QUERY 3: Check cancellation effectiveness
-- =====================================================

SELECT 
    ce.campaign_type,
    ce.error_message,
    ce.created_at,
    ce.updated_at,
    EXTRACT(EPOCH FROM (ce.updated_at - ce.created_at)) as seconds_to_cancel
FROM campaign_execution ce
WHERE ce.status = 'cancelled'
  AND ce.customer_id = :customer_id
ORDER BY ce.updated_at DESC;


-- =====================================================
-- QUERY 4: Verify index usage (PostgreSQL)
-- =====================================================

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
UPDATE campaign_execution 
SET status = 'cancelled', 
    error_message = 'Test cancellation',
    updated_at = NOW()
WHERE customer_id = '00000000-0000-0000-0000-000000000001'::UUID
  AND store_id = '00000000-0000-0000-0000-000000000002'::UUID
  AND campaign_type IN ('cart_abandonment', 'browse_abandonment')
  AND status = 'pending';

-- Expected output should show:
-- Index Scan using idx_campaign_execution_customer_store


-- =====================================================
-- QUERY 5: Check customer journey state
-- =====================================================

SELECT 
    cjs.customer_id,
    cjs.store_id,
    cjs.current_state,
    cjs.previous_state,
    cjs.transition_reason,
    cjs.entered_at,
    cjs.updated_at
FROM customer_journey_states cjs
WHERE cjs.customer_id = :customer_id
  AND cjs.store_id = :store_id;


-- =====================================================
-- QUERY 6: Verify scheduler query (only pending campaigns)
-- =====================================================

SELECT 
    ce.id,
    ce.campaign_type,
    ce.status,
    ce.scheduled_at,
    NOW() as current_time,
    (ce.scheduled_at - NOW()) as time_until_execution
FROM campaign_execution ce
WHERE ce.status = 'pending'
  AND ce.scheduled_at <= NOW()
  AND ce.customer_id = :customer_id
ORDER BY ce.scheduled_at ASC;


-- =====================================================
-- QUERY 7: Summary statistics for cancelled campaigns
-- =====================================================

SELECT 
    ce.campaign_type,
    COUNT(*) as total_cancelled,
    AVG(EXTRACT(EPOCH FROM (ce.updated_at - ce.created_at))) as avg_seconds_to_cancel,
    MIN(ce.created_at) as first_cancelled,
    MAX(ce.created_at) as last_cancelled
FROM campaign_execution ce
WHERE ce.status = 'cancelled'
  AND ce.customer_id = :customer_id
GROUP BY ce.campaign_type
ORDER BY total_cancelled DESC;


-- =====================================================
-- QUERY 8: Check for any failed cancellations
-- =====================================================

SELECT 
    ce.id,
    ce.campaign_type,
    ce.status,
    ce.error_message,
    ce.created_at
FROM campaign_execution ce
WHERE ce.status = 'failed'
  AND ce.customer_id = :customer_id
ORDER BY ce.created_at DESC;


-- =====================================================
-- QUERY 9: Verify no duplicate pending campaigns
-- =====================================================

SELECT 
    ce.customer_id,
    ce.store_id,
    ce.campaign_type,
    COUNT(*) as pending_count
FROM campaign_execution ce
WHERE ce.status = 'pending'
GROUP BY ce.customer_id, ce.store_id, ce.campaign_type
HAVING COUNT(*) > 1;

-- Should return 0 rows (no duplicates)


-- =====================================================
-- QUERY 10: Test the cancellation operation manually
-- =====================================================

-- First, create a test campaign (run this in a transaction)
BEGIN;

-- Insert a test campaign
INSERT INTO campaign_execution (
    decision_id, 
    store_id, 
    customer_id, 
    campaign_type, 
    status, 
    scheduled_at,
    created_at,
    updated_at
) VALUES (
    gen_random_uuid(),
    :store_id::UUID,
    :customer_id::UUID,
    'cart_abandonment',
    'pending',
    NOW() + INTERVAL '1 hour',
    NOW(),
    NOW()
) RETURNING id;

-- Then cancel it
UPDATE campaign_execution 
SET status = 'cancelled', 
    error_message = 'Manual test cancellation',
    updated_at = NOW()
WHERE customer_id = :customer_id::UUID
  AND store_id = :store_id::UUID
  AND campaign_type IN ('cart_abandonment')
  AND status = 'pending'
RETURNING id, status, error_message;

-- Verify it's cancelled
SELECT id, campaign_type, status, error_message 
FROM campaign_execution 
WHERE customer_id = :customer_id::UUID;

ROLLBACK;  -- Or COMMIT if you want to keep the test data


-- =====================================================
-- QUERY 11: Check campaign execution by state
-- =====================================================

SELECT 
    cjs.current_state,
    ce.campaign_type,
    ce.status,
    COUNT(*) as count
FROM customer_journey_states cjs
JOIN campaign_execution ce ON cjs.customer_id = ce.customer_id AND cjs.store_id = ce.store_id
WHERE ce.customer_id = :customer_id
GROUP BY cjs.current_state, ce.campaign_type, ce.status
ORDER BY cjs.current_state, ce.campaign_type, ce.status;


-- =====================================================
-- QUERY 12: Verify the new index exists
-- =====================================================

SELECT 
    indexname,
    indexdef
FROM pg_indexes
WHERE tablename = 'campaign_execution'
  AND indexname = 'idx_campaign_execution_customer_store';

-- Should return the index definition
