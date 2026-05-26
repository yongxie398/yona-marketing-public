-- Add content_template_id column to messages table
ALTER TABLE messages ADD COLUMN IF NOT EXISTS content_template_id UUID REFERENCES content_templates(id);

-- Create index for better query performance
CREATE INDEX IF NOT EXISTS idx_messages_content_template_id ON messages(content_template_id);
