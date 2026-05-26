-- Migration: 020_add_fk_store_billing_quotas.sql
-- Date: 2026-04-28
-- Description: Add missing foreign key constraint on store_billing_quotas.store_id
-- Fixes: GAP-5 — store_billing_quotas.store_id has no FK constraint

-- Step 1: Delete any orphaned quota records (store_id references a non-existent store)
DELETE FROM store_billing_quotas
WHERE store_id NOT IN (SELECT id FROM stores);

-- Step 2: Add the foreign key constraint
ALTER TABLE store_billing_quotas
ADD CONSTRAINT fk_store_billing_quotas_store_id
FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE CASCADE;

-- Verification
-- SELECT conname FROM pg_constraint WHERE conrelid = 'store_billing_quotas'::regclass AND contype = 'f';
