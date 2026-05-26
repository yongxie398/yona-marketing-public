-- Migration: Create gdpr_data_exports table for tracking GDPR data export requests
-- Stores customer data export results for merchant access within the 30-day compliance window

CREATE TABLE IF NOT EXISTS gdpr_data_exports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shop_domain VARCHAR(255) NOT NULL,
    customer_id VARCHAR(255),
    customer_email VARCHAR(255),
    webhook_id VARCHAR(255),
    export_data JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    delivered_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '30 days'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for querying pending exports
CREATE INDEX IF NOT EXISTS idx_gdpr_data_exports_pending ON gdpr_data_exports (status, created_at DESC) WHERE status = 'pending';

-- Index for querying by shop domain
CREATE INDEX IF NOT EXISTS idx_gdpr_data_exports_shop ON gdpr_data_exports (shop_domain, created_at DESC);

-- Index for expired exports cleanup
CREATE INDEX IF NOT EXISTS idx_gdpr_data_exports_expires ON gdpr_data_exports (expires_at) WHERE status = 'pending';
