-- Migration: 030_fix_email_preferences_timezone.sql
-- Date: 2026-04-28
-- Description: Fix email_preferences timestamps to use timestamp with time zone
-- Fixes: PP-8 — email_preferences timestamps are without timezone

ALTER TABLE email_preferences ALTER COLUMN created_at TYPE timestamp with time zone
USING created_at AT TIME ZONE 'UTC';

ALTER TABLE email_preferences ALTER COLUMN updated_at TYPE timestamp with time zone
USING updated_at AT TIME ZONE 'UTC';

ALTER TABLE email_preferences ALTER COLUMN unsubscribed_at TYPE timestamp with time zone
USING unsubscribed_at AT TIME ZONE 'UTC';

-- Verification
-- SELECT column_name, data_type FROM information_schema.columns 
-- WHERE table_name = 'email_preferences' AND column_name IN ('created_at', 'updated_at', 'unsubscribed_at');
