-- Migration: 029_add_message_content_columns.sql
-- Date: 2026-04-28
-- Description: Add subject, content, and is_ai_generated columns to messages table
-- Fixes: PP-7 — messages table missing key columns for audit and debugging

ALTER TABLE messages ADD COLUMN IF NOT EXISTS subject TEXT;
ALTER TABLE messages ADD COLUMN IF NOT EXISTS content TEXT;
ALTER TABLE messages ADD COLUMN IF NOT EXISTS is_ai_generated BOOLEAN DEFAULT FALSE;

-- Verification
-- SELECT column_name, data_type FROM information_schema.columns 
-- WHERE table_name = 'messages' AND column_name IN ('subject', 'content', 'is_ai_generated');
