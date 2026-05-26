-- Migration: Drop products table
-- Date: 2026-02-28
-- Description: Removes the unused products table and its index

-- Drop the index first
DROP INDEX IF EXISTS idx_products_image_url;

-- Drop the products table with CASCADE to remove dependent objects (like variants table)
DROP TABLE IF EXISTS products CASCADE;
