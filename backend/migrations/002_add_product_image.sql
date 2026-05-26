-- Migration: Add product image URL column
-- Date: 2026-02-28
-- Description: Adds image_url column to products table for email product images

-- ============================================================================
-- 1. PRODUCTS TABLE - Add image_url column
-- ============================================================================

ALTER TABLE products 
ADD COLUMN IF NOT EXISTS image_url TEXT;

-- Add index for image lookups
CREATE INDEX IF NOT EXISTS idx_products_image_url ON products(image_url) 
WHERE image_url IS NOT NULL;
