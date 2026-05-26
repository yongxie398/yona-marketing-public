-- Migration script to add delivery status fields to messages table

ALTER TABLE messages 
ADD COLUMN message_id VARCHAR(100),
ADD COLUMN subject TEXT,
ADD COLUMN content TEXT,
ADD COLUMN error_details TEXT,
ADD COLUMN delivered_at TIMESTAMPTZ,
ADD COLUMN opened_at TIMESTAMPTZ,
ADD COLUMN clicked_at TIMESTAMPTZ,
ADD COLUMN created_at TIMESTAMPTZ DEFAULT NOW();

-- Update existing rows with default values
UPDATE messages SET created_at = NOW() WHERE created_at IS NULL;

-- Add index for message_id for faster lookup from webhooks
CREATE INDEX IF NOT EXISTS idx_messages_message_id ON messages(message_id);

-- Update the email_delivery_logs table to match our new approach
-- We're consolidating delivery status into the messages table
ALTER TABLE email_delivery_logs 
ADD COLUMN delivered_at TIMESTAMPTZ,
ADD COLUMN opened_at TIMESTAMPTZ,
ADD COLUMN clicked_at TIMESTAMPTZ;
