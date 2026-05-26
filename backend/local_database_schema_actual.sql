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
    tenant_id uuid,
    store_id uuid,
    revenue_amount numeric,
    fee_percentage numeric,
    billed_at timestamp with time zone DEFAULT now()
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
    order_id uuid,
    message_id uuid,
    attributed_amount numeric,
    attribution_model character varying DEFAULT 'last_ai_touch'::character varying,
    attributed_at timestamp with time zone DEFAULT now()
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
    frequency_caps jsonb DEFAULT '{"daily": 1, "weekly": 3}'::jsonb,
    paused boolean DEFAULT false,
    config_updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    created_at timestamp with time zone DEFAULT now(),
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

