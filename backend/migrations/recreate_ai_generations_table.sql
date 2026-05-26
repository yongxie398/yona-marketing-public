-- Migration: Recreate ai_generations table for AI generation analytics
-- Created: 2026-04-26
-- Purpose: Restore ai_generations table that was previously removed

-- Drop table if exists (for clean recreation)
DROP TABLE IF EXISTS ai_generations CASCADE;

-- Create ai_generations table
CREATE TABLE ai_generations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id UUID NOT NULL REFERENCES ai_decisions(id) ON DELETE CASCADE,
    model VARCHAR(50),
    prompt TEXT,
    generated_subject TEXT,
    generated_body TEXT,
    latency_ms INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index for decision lookups
CREATE INDEX idx_ai_generations_decision_id ON ai_generations(decision_id);

-- Index for time-based queries
CREATE INDEX idx_ai_generations_created_at ON ai_generations(created_at);

-- Add comment for documentation
COMMENT ON TABLE ai_generations IS 'Stores AI generation records for analytics and debugging of AI-generated marketing content';
