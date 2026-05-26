-- Migration to add store_id column to ai_decisions table
-- This aligns the schema with the Shopify app's expectations

-- Add store_id column to ai_decisions table
ALTER TABLE ai_decisions ADD COLUMN IF NOT EXISTS store_id UUID;

-- Update existing records to have store_id based on their context
UPDATE ai_decisions 
SET store_id = ac.store_id
FROM ai_contexts ac
WHERE ai_decisions.context_id = ac.id
AND ai_decisions.store_id IS NULL;

-- Add foreign key constraint
ALTER TABLE ai_decisions 
ADD CONSTRAINT fk_ai_decisions_store_id 
FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE CASCADE;

-- Make store_id non-nullable after updating existing records
ALTER TABLE ai_decisions 
ALTER COLUMN store_id SET NOT NULL;

-- Create index for performance
CREATE INDEX IF NOT EXISTS idx_ai_decisions_store_id ON ai_decisions(store_id);

-- Verify the migration
SELECT 
    COUNT(*) as total_decisions,
    COUNT(store_id) as decisions_with_store_id
FROM ai_decisions;