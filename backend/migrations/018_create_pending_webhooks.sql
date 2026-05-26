-- Migration: Create pending_webhooks table for billing webhook retry mechanism
-- Replaces the in-memory _pending_webhooks list with a persistent, database-backed queue

CREATE TABLE IF NOT EXISTS pending_webhooks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shop_domain VARCHAR(255) NOT NULL,
    webhook_topic VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    retry_after TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for querying pending webhooks that are ready for retry
CREATE INDEX IF NOT EXISTS idx_pending_webhooks_retry ON pending_webhooks (status, retry_after) WHERE status = 'pending';

-- Index for querying permanently failed webhooks
CREATE INDEX IF NOT EXISTS idx_pending_webhooks_failed ON pending_webhooks (status, created_at DESC) WHERE status = 'permanently_failed';

-- Index for querying by shop domain
CREATE INDEX IF NOT EXISTS idx_pending_webhooks_shop ON pending_webhooks (shop_domain, status);
