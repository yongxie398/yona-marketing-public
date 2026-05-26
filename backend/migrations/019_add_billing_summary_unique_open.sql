-- Migration: 019_add_billing_summary_unique_open.sql
-- Date: 2026-04-28
-- Description: Add partial unique index to enforce at most 1 open billing summary per store
-- Fixes: GAP-1 — Billing Summary Proliferation (multiple overlapping summaries)

-- Step 1: Find and fix any stores with multiple open summaries
-- Keep the most recent open summary and close the rest
DO $$
DECLARE
    rec RECORD;
    duplicate_count INTEGER := 0;
BEGIN
    FOR rec IN 
        SELECT store_id, COUNT(*) as cnt
        FROM store_billing_summaries
        WHERE status = 'open'
        GROUP BY store_id
        HAVING COUNT(*) > 1
    LOOP
        -- Close all but the most recently created open summary for this store
        UPDATE store_billing_summaries
        SET status = 'closed', updated_at = NOW()
        WHERE store_id = rec.store_id
        AND status = 'open'
        AND id NOT IN (
            SELECT id FROM store_billing_summaries
            WHERE store_id = rec.store_id AND status = 'open'
            ORDER BY created_at DESC
            LIMIT 1
        );
        
        duplicate_count := duplicate_count + 1;
        RAISE NOTICE 'Fixed store %: closed duplicate open summaries', rec.store_id;
    END LOOP;
    
    RAISE NOTICE 'Fixed % stores with duplicate open summaries', duplicate_count;
END $$;

-- Step 2: Create partial unique index to prevent future violations
-- This ensures at most 1 row per store_id where status = 'open'
CREATE UNIQUE INDEX IF NOT EXISTS idx_store_billing_summaries_unique_open
ON store_billing_summaries (store_id)
WHERE status = 'open';

-- Verification: Check that no stores have multiple open summaries
-- SELECT store_id, COUNT(*) FROM store_billing_summaries WHERE status = 'open' GROUP BY store_id HAVING COUNT(*) > 1;
