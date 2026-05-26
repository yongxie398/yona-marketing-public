-- Schema Generated from Local Database Instance
-- Based on actual tables in the local PostgreSQL database
-- This reflects the real schema as of February 2026

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ai_contexts table
CREATE TABLE IF NOT EXISTS ai_contexts (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    store_id uuid,
    customer_id uuid,
    trigger_event_id uuid,
    context_payload jsonb,
    created_at timestamp with time zone DEFAULT now()
);

-- ai_decisions table
CREATE TABLE IF NOT EXISTS ai_decisions (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    context_id uuid,
    decision_type character varying,
    campaign_type character varying,
    channel character varying DEFAULT 'email'::character varying,
    scheduled_at timestamp with time zone,
    decision_reason text,
    created_at timestamp with time zone DEFAULT now(),
    store_id uuid NOT NULL
);

-- ai_generations table
CREATE TABLE IF NOT EXISTS ai_generations (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    decision_id uuid,
    model character varying,
    prompt text,
    generated_subject text,
    generated_body text,
    latency_ms integer,
    created_at timestamp with time zone DEFAULT now()
);

-- billing_events table
CREATE TABLE IF NOT EXISTS billing_events (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    tenant_id uuid REFERENCES tenants(id),
    store_id uuid REFERENCES stores(id),
    order_id uuid REFERENCES orders(id),          -- Link to recovered order
    message_id uuid REFERENCES messages(id),       -- Link to attribution message
    revenue_amount numeric(12,2) NOT NULL,         -- Amount recovered
    fee_percentage numeric(5,2) NOT NULL,          -- 1.5% for Growth, 2.5% for Starter
    calculated_fee numeric(12,2) NOT NULL,         -- Actual fee charged (revenue_amount * fee_percentage)
    plan_type varchar(20) DEFAULT 'starter',       -- 'starter' or 'growth'
    attribution_window_days integer DEFAULT 7,     -- Days between message click and order
    billing_status varchar(20) DEFAULT 'pending',  -- 'pending', 'charged', 'failed'
    billed_at timestamp with time zone DEFAULT now(),
    created_at timestamp with time zone DEFAULT now()
);

-- Store billing quotas table for cost control
CREATE TABLE IF NOT EXISTS store_billing_quotas (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id uuid REFERENCES stores(id) NOT NULL,
    monthly_budget numeric(10,2) DEFAULT 10.00,    -- Per-store AI budget ($5-$10)
    current_monthly_spent numeric(10,2) DEFAULT 0, -- Current month's AI costs
    current_monthly_recovered numeric(12,2) DEFAULT 0, -- Current month's recovered revenue
    reset_date date,                               -- Monthly quota reset date
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

-- content_templates table
CREATE TABLE IF NOT EXISTS content_templates (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    campaign_type character varying,
    subject_tpl text,
    body_tpl text
);

-- customer_journey_state table
CREATE TABLE IF NOT EXISTS customer_journey_state (
    store_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    current_state character varying DEFAULT 'browsing'::character varying,
    previous_state character varying,
    transition_reason character varying,
    entered_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    metadata jsonb
);

-- customers table
CREATE TABLE IF NOT EXISTS customers (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    store_id uuid,
    external_customer_id character varying,
    email character varying,
    first_name character varying,
    last_name character varying,
    created_at timestamp with time zone DEFAULT now(),
    email_opt_in boolean DEFAULT false,
    sms_opt_in boolean DEFAULT false,
    updated_at timestamp with time zone DEFAULT now()
);

-- events table
CREATE TABLE IF NOT EXISTS events (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    store_id uuid,
    customer_id uuid,
    event_type character varying,
    occurred_at timestamp with time zone DEFAULT now(),
    payload jsonb,
    created_at timestamp with time zone DEFAULT now()
);

-- fatigue_state table
CREATE TABLE IF NOT EXISTS fatigue_state (
    store_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    messages_24h integer DEFAULT 0,
    messages_7d integer DEFAULT 0,
    last_sent_at timestamp with time zone
);

-- messages table
CREATE TABLE IF NOT EXISTS messages (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    store_id uuid,
    customer_id uuid,
    decision_id uuid,
    channel character varying DEFAULT 'email'::character varying,
    status character varying DEFAULT 'pending'::character varying,
    sent_at timestamp with time zone
);

-- orders table
CREATE TABLE IF NOT EXISTS orders (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    store_id uuid,
    customer_id uuid,
    external_order_id character varying,
    total_amount numeric,
    currency character varying DEFAULT 'USD'::character varying,
    ordered_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now()
);

-- products table
CREATE TABLE IF NOT EXISTS products (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    store_id uuid,
    external_product_id character varying,
    title character varying,
    category character varying,
    price numeric,
    margin_estimate numeric,
    status character varying DEFAULT 'active'::character varying
);

-- revenue_attributions table
CREATE TABLE IF NOT EXISTS revenue_attributions (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    order_id uuid REFERENCES orders(id),
    message_id uuid REFERENCES messages(id),
    customer_id uuid REFERENCES customers(id),
    attributed_amount numeric(12,2),               -- Amount attributed to AI
    attribution_model varchar(50) DEFAULT 'last_ai_touch',
    attribution_window_days integer DEFAULT 7,     -- Attribution window
    attribution_reason text,                       -- Explanation for audit trail
    is_billable boolean DEFAULT true,              -- Whether this can be billed
    attributed_at timestamp with time zone DEFAULT now(),
    created_at timestamp with time zone DEFAULT now()
);

-- store_metrics_daily table
CREATE TABLE IF NOT EXISTS store_metrics_daily (
    store_id uuid NOT NULL,
    date date NOT NULL,
    messages_sent integer DEFAULT 0,
    revenue_attributed numeric DEFAULT 0.00
);

-- stores table
CREATE TABLE IF NOT EXISTS stores (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    tenant_id uuid,
    platform character varying DEFAULT 'shopify'::character varying,
    platform_store_id character varying,
    domain character varying,
    currency character varying DEFAULT 'USD'::character varying,
    brand_tone character varying DEFAULT 'friendly'::character varying,
    status character varying DEFAULT 'active'::character varying,
    installed_at timestamp with time zone DEFAULT now(),
    frequency_caps jsonb DEFAULT '{"daily": 20, "weekly": 500}'::jsonb,
    paused boolean DEFAULT false,
    config_updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    name character varying,
    access_token character varying,
    hmac_secret character varying
);

-- tenants table
CREATE TABLE IF NOT EXISTS tenants (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    name character varying,
    plan character varying DEFAULT 'free'::character varying,
    status character varying DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now()
);

-- variants table
CREATE TABLE IF NOT EXISTS variants (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    product_id uuid,
    external_variant_id character varying,
    price numeric,
    inventory_quantity integer
);



-- Row Level Security (RLS) for multi-tenancy
-- Enable RLS on tables that need tenant isolation
ALTER TABLE stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_contexts ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_decisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE fatigue_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE revenue_attributions ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_metrics_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_generations ENABLE ROW LEVEL SECURITY;
ALTER TABLE content_templates ENABLE ROW LEVEL SECURITY;

-- RLS Policies for tenant isolation
-- These policies assume you're using Supabase Auth and JWT claims
-- The policies restrict access based on the authenticated user's tenant
CREATE POLICY tenant_isolation_policy ON stores FOR ALL USING (
    tenant_id = auth.uid() OR 
    tenant_id = (SELECT user_tenant_id FROM user_tenants WHERE user_id = auth.uid())
);

CREATE POLICY tenant_isolation_policy ON customers FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenant_id FROM user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON events FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenant_id FROM user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON ai_contexts FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON ai_decisions FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON fatigue_state FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON messages FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

-- Add indexes for performance optimization
CREATE INDEX IF NOT EXISTS idx_customers_store_id ON customers(store_id);
CREATE INDEX IF NOT EXISTS idx_events_store_id ON events(store_id);
CREATE INDEX IF NOT EXISTS idx_events_customer_id ON events(customer_id);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_messages_store_id ON messages(store_id);
CREATE INDEX IF NOT EXISTS idx_messages_customer_id ON messages(customer_id);
CREATE INDEX IF NOT EXISTS idx_messages_decision_id ON messages(decision_id);
CREATE INDEX IF NOT EXISTS idx_orders_store_id ON orders(store_id);
CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_products_store_id ON products(store_id);

-- ============================================================================
-- Auto-update triggers for updated_at columns
-- ============================================================================

-- Stores table updated_at trigger
CREATE OR REPLACE FUNCTION update_stores_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trigger_stores_updated_at ON stores;
CREATE TRIGGER trigger_stores_updated_at
    BEFORE UPDATE ON stores
    FOR EACH ROW
    EXECUTE FUNCTION update_stores_updated_at();
