-- Migration: Create gdpr_audit_logs table for persistent GDPR compliance audit trail
-- This table provides a queryable, persistent record of all GDPR operations
-- for compliance verification and regulatory audit purposes.

CREATE TABLE IF NOT EXISTS gdpr_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shop_domain VARCHAR(255) NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    customer_id VARCHAR(255),
    customer_email VARCHAR(255),
    webhook_id VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'success',
    details JSONB DEFAULT '{}',
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for querying by shop domain and date range (most common audit queries)
CREATE INDEX IF NOT EXISTS idx_gdpr_audit_logs_shop_domain ON gdpr_audit_logs (shop_domain, created_at DESC);

-- Index for querying by action type
CREATE INDEX IF NOT EXISTS idx_gdpr_audit_logs_action_type ON gdpr_audit_logs (action_type, created_at DESC);

-- Index for querying by customer
CREATE INDEX IF NOT EXISTS idx_gdpr_audit_logs_customer ON gdpr_audit_logs (customer_id, customer_email);

-- Index for querying failed operations
CREATE INDEX IF NOT EXISTS idx_gdpr_audit_logs_status ON gdpr_audit_logs (status) WHERE status = 'failed';
