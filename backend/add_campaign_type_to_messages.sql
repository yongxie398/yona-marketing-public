-- Add campaign_type column to messages table
ALTER TABLE messages ADD COLUMN IF NOT EXISTS campaign_type VARCHAR(50);

-- Create index for better query performance
CREATE INDEX IF NOT EXISTS idx_messages_campaign_type ON messages(campaign_type);
