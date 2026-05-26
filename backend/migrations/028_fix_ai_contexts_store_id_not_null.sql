-- Migration: 028_fix_ai_contexts_store_id_not_null.sql
-- Date: 2026-04-28
-- Description: Fix ai_contexts records with NULL store_id and add NOT NULL constraint
-- Fixes: PP-4 — ai_contexts with store_id = NULL breaks campaign execution

-- Step 1: Fix existing records with NULL store_id
-- Try to infer store_id from the associated event or decision
UPDATE ai_contexts ac
SET store_id = ad.store_id
FROM ai_decisions ad
WHERE ad.context_id = ac.id
AND ac.store_id IS NULL
AND ad.store_id IS NOT NULL;

-- Step 2: Delete any remaining records with NULL store_id that can't be fixed
DELETE FROM ai_contexts WHERE store_id IS NULL;

-- Step 3: Add NOT NULL constraint
ALTER TABLE ai_contexts ALTER COLUMN store_id SET NOT NULL;

-- Verification
-- SELECT COUNT(*) FROM ai_contexts WHERE store_id IS NULL;
