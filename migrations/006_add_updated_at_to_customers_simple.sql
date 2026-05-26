-- Migration: Add updated_at column to customers table (Simple version)
-- This adds the missing updated_at column that's needed for proper customer record updates

-- Add updated_at column to customers table
ALTER TABLE customers 
ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

-- Verify the column was added
SELECT column_name, data_type, is_nullable 
FROM information_schema.columns 
WHERE table_name = 'customers' AND column_name = 'updated_at';