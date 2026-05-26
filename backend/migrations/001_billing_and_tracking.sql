-- Migration: Billing and Click Tracking Schema
-- Date: 2026-02-20
-- Description: Adds tables and columns for billing, subscriptions, and click tracking

-- ============================================================================
-- 1. MESSAGES TABLE - Add tracking columns
-- ============================================================================

ALTER TABLE messages 
ADD COLUMN IF NOT EXISTS opened_at TIMESTAMP WITH TIME ZONE,
ADD COLUMN IF NOT EXISTS clicked_at TIMESTAMP WITH TIME ZONE;

-- Add index for click tracking queries
CREATE INDEX IF NOT EXISTS idx_messages_clicked_at ON messages(clicked_at) 
WHERE clicked_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_messages_customer_clicked ON messages(customer_id, clicked_at DESC);

-- ============================================================================
-- 2. PLANS TABLE - Pricing plans for merchants
-- ============================================================================

CREATE TABLE IF NOT EXISTS plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    
    price_monthly NUMERIC(10, 2) DEFAULT 0,
    price_annually NUMERIC(10, 2),
    
    revenue_share_percentage NUMERIC(5, 2) DEFAULT 0,
    free_tier_amount NUMERIC(12, 2) DEFAULT 0,
    
    ai_budget_monthly NUMERIC(10, 2) DEFAULT 7.50,
    ai_messages_limit INTEGER DEFAULT 20,
    
    features TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Insert default plans
INSERT INTO plans (name, slug, description, price_monthly, revenue_share_percentage, free_tier_amount, features, is_active)
VALUES 
    ('Starter', 'starter', 'Free to install. Pay only when you recover revenue.', 0, 8.0, 200.0, 'Up to 20 AI emails/month,$200 free recovered revenue,8% fee on recovered revenue above free tier', TRUE),
    ('Growth', 'growth', 'For stores with higher recovery volume. Lower fee rate.', 0, 5.0, 0.0, 'Unlimited AI emails,5% fee on all recovered revenue,Priority support,Advanced analytics', TRUE)
ON CONFLICT (slug) DO NOTHING;

-- ============================================================================
-- 3. SUBSCRIPTIONS TABLE - Store subscription records
-- ============================================================================

CREATE TABLE IF NOT EXISTS subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    plan_id UUID NOT NULL REFERENCES plans(id),
    status VARCHAR(20) DEFAULT 'active',
    current_period_start TIMESTAMP WITH TIME ZONE NOT NULL,
    current_period_end TIMESTAMP WITH TIME ZONE NOT NULL,
    trial_ends_at TIMESTAMP WITH TIME ZONE,
    cancel_at_period_end BOOLEAN DEFAULT FALSE,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    
    shopify_recurring_charge_id VARCHAR(255),
    shopify_status VARCHAR(50),
    shopify_capped_amount NUMERIC(10, 2),
    shopify_balance_used NUMERIC(10, 2) DEFAULT 0,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    UNIQUE(store_id)
);

CREATE INDEX IF NOT EXISTS idx_subscriptions_store ON subscriptions(store_id);
CREATE INDEX IF NOT EXISTS idx_subscriptions_status ON subscriptions(status);

-- ============================================================================
-- 4. PAYMENTS TABLE - Payment records
-- ============================================================================

CREATE TABLE IF NOT EXISTS payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    subscription_id UUID REFERENCES subscriptions(id) ON DELETE SET NULL,
    amount NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    status VARCHAR(20) DEFAULT 'pending',
    payment_method VARCHAR(50),
    payment_intent_id VARCHAR(255),
    invoice_number VARCHAR(50),
    invoice_url VARCHAR(500),
    processed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_payments_store ON payments(store_id);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);

-- ============================================================================
-- 5. USAGE_RECORDS TABLE - Track usage metrics
-- ============================================================================

CREATE TABLE IF NOT EXISTS usage_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    subscription_id UUID NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    metric VARCHAR(100) NOT NULL,
    quantity INTEGER DEFAULT 0,
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_records_store ON usage_records(store_id);
CREATE INDEX IF NOT EXISTS idx_usage_records_metric ON usage_records(metric);

-- ============================================================================
-- 6. INVOICES TABLE - Billing invoices
-- ============================================================================

CREATE TABLE IF NOT EXISTS invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    subscription_id UUID REFERENCES subscriptions(id) ON DELETE SET NULL,
    
    shopify_usage_charge_id VARCHAR(255),
    shopify_recurring_charge_id VARCHAR(255),
    shopify_billing_on TIMESTAMP WITH TIME ZONE,
    
    number VARCHAR(50) UNIQUE NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    amount NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    description TEXT,
    
    order_reference VARCHAR(255),
    recovered_amount NUMERIC(12, 2),
    fee_percentage NUMERIC(5, 2),
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_invoices_store ON invoices(store_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);

-- ============================================================================
-- 7. BILLING_EVENTS TABLE - Update existing table
-- ============================================================================

ALTER TABLE billing_events 
ADD COLUMN IF NOT EXISTS order_id UUID REFERENCES orders(id),
ADD COLUMN IF NOT EXISTS message_id UUID REFERENCES messages(id),
ADD COLUMN IF NOT EXISTS calculated_fee NUMERIC(12, 2),
ADD COLUMN IF NOT EXISTS plan_type VARCHAR(20) DEFAULT 'starter',
ADD COLUMN IF NOT EXISTS attribution_window_days INTEGER DEFAULT 7,
ADD COLUMN IF NOT EXISTS billing_status VARCHAR(20) DEFAULT 'pending';

CREATE INDEX IF NOT EXISTS idx_billing_events_store ON billing_events(store_id);
CREATE INDEX IF NOT EXISTS idx_billing_events_order ON billing_events(order_id);
CREATE INDEX IF NOT EXISTS idx_billing_events_message ON billing_events(message_id);

-- ============================================================================
-- 8. STORE_BILLING_SUMMARIES TABLE - Monthly billing summaries
-- ============================================================================

CREATE TABLE IF NOT EXISTS store_billing_summaries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    billing_period_start TIMESTAMP WITH TIME ZONE NOT NULL,
    billing_period_end TIMESTAMP WITH TIME ZONE NOT NULL,
    
    total_recovered_revenue NUMERIC(12, 2) DEFAULT 0,
    free_tier_remaining NUMERIC(12, 2) DEFAULT 200,
    billable_revenue NUMERIC(12, 2) DEFAULT 0,
    calculated_fee NUMERIC(12, 2) DEFAULT 0,
    
    ai_messages_sent INTEGER DEFAULT 0,
    ai_cost_incurred NUMERIC(10, 2) DEFAULT 0,
    emails_sent INTEGER DEFAULT 0,
    
    status VARCHAR(20) DEFAULT 'open',
    invoice_id UUID REFERENCES invoices(id),
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    UNIQUE(store_id, billing_period_start)
);

CREATE INDEX IF NOT EXISTS idx_billing_summaries_store ON store_billing_summaries(store_id);

-- ============================================================================
-- 9. PLATFORM_SAFETY_SETTINGS TABLE - Platform-wide settings
-- ============================================================================

CREATE TABLE IF NOT EXISTS platform_safety_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    setting_key VARCHAR(100) UNIQUE NOT NULL,
    setting_value BOOLEAN NOT NULL DEFAULT TRUE,
    description TEXT,
    updated_by UUID,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Insert default safety settings
INSERT INTO platform_safety_settings (setting_key, setting_value, description)
VALUES 
    ('platform_ai_enabled', TRUE, 'Master switch for all AI features'),
    ('global_template_mode', FALSE, 'When TRUE, only approved templates are used'),
    ('non_revenue_flows_enabled', TRUE, 'Enable non-revenue generating flows'),
    ('new_store_onboarding_enabled', TRUE, 'Allow new store installations')
ON CONFLICT (setting_key) DO NOTHING;

-- ============================================================================
-- 10. EVENTS TABLE - Add index for click events
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_type_occurred ON events(event_type, occurred_at DESC);

-- ============================================================================
-- MIGRATION COMPLETE
-- ============================================================================
