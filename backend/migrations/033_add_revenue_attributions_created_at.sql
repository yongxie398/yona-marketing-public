-- Migration: Add created_at column to revenue_attributions
-- This distinguishes record creation time from attribution calculation time (attributed_at)

ALTER TABLE revenue_attributions ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW();

-- Backfill existing records using attributed_at as a reasonable proxy
UPDATE revenue_attributions SET created_at = attributed_at WHERE created_at IS NULL;
