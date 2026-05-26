-- Migration: Drop unused tables
-- Date: 2026-04-08
-- Description: Removes tables that were never populated or used

-- Drop unused tables
DROP TABLE IF EXISTS ai_generations CASCADE;
DROP TABLE IF EXISTS payments CASCADE;
DROP TABLE IF EXISTS platform_safety_settings CASCADE;
DROP TABLE IF EXISTS usage_records CASCADE;
DROP TABLE IF EXISTS variants CASCADE;

-- Note: product_view_sessions is kept and fixed
