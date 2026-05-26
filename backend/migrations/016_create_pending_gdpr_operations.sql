-- Migration: Create pending_gdpr_operations table for retry mechanism
-- Stores failed GDPR operations for automatic retry with exponential backoff

CREATE TABLE IF NOT EXISTS pending_gdpr_operations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shop_domain VARCHAR(255) NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    customer_id VARCHAR(255),
    customer_email VARCHAR(255),
    webhook_id VARCHAR(255),
    payload JSONB DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    retry_after TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for querying pending operations that are ready for retry
CREATE INDEX IF NOT EXISTS idx_pending_gdpr_ops_retry ON pending_gdpr_operations (status, retry_after) WHERE status = 'pending';

-- Index for querying permanently failed operations
CREATE INDEX IF NOT EXISTS idx_pending_gdpr_ops_failed ON pending_gdpr_operations (status, created_at DESC) WHERE status = 'permanently_failed';

-- Index for querying by shop domain
CREATE INDEX IF NOT EXISTS idx_pending_gdpr_ops_shop ON pending_gdpr_operations (shop_domain, status);
