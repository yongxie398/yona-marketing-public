-- DDL Script to fix missing created_at columns
-- This script adds the created_at column to tables that are missing it

-- 1. Add created_at to events table
ALTER TABLE IF EXISTS events 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 2. Add created_at to stores table
ALTER TABLE IF EXISTS stores 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 3. Add created_at to messages table
ALTER TABLE IF EXISTS messages 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 4. Add created_at to ai_contexts table (if it exists)
ALTER TABLE IF EXISTS ai_contexts 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 5. Add created_at to ai_decisions table (if it exists)
ALTER TABLE IF EXISTS ai_decisions 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 6. Add created_at to fatigue_state table (if it exists)
ALTER TABLE IF EXISTS fatigue_state 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 7. Add created_at to revenue_attributions table (if it exists)
ALTER TABLE IF EXISTS revenue_attributions 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 8. Add created_at to tenants table (if it exists)
ALTER TABLE IF EXISTS tenants 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 9. Add created_at to customers table (if it exists)
ALTER TABLE IF EXISTS customers 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 10. Add created_at to products table (if it exists)
ALTER TABLE IF EXISTS products 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 11. Add created_at to orders table (if it exists)
ALTER TABLE IF EXISTS orders 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- 12. Add created_at to content_templates table (if it exists)
ALTER TABLE IF EXISTS content_templates 
ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();

-- Verify the changes
SELECT 'events' AS table_name, column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'events' AND column_name = 'created_at'
UNION ALL
SELECT 'stores' AS table_name, column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'stores' AND column_name = 'created_at'
UNION ALL
SELECT 'messages' AS table_name, column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'messages' AND column_name = 'created_at';
