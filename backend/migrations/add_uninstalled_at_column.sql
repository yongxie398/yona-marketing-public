-- Migration: Add uninstalled_at column to stores table
-- This column tracks when a store was uninstalled

ALTER TABLE stores
ADD COLUMN IF NOT EXISTS uninstalled_at TIMESTAMP WITH TIME ZONE;

-- Add index for querying uninstalled stores
CREATE INDEX IF NOT EXISTS idx_stores_uninstalled_at ON stores(uninstalled_at)
WHERE uninstalled_at IS NOT NULL;
