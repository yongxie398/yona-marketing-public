-- RLS Policies for Multi-Tenant Isolation
-- Apply these policies after the base schema is created

-- Enable RLS on tables
-- Stores table: Users can access rows where store belongs to their tenant
ALTER TABLE stores ENABLE ROW LEVEL SECURITY;
CREATE POLICY stores_tenant_isolation_policy ON stores
    FOR ALL TO PUBLIC
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

-- Customers table: Users can access rows where customer belongs to their store
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
CREATE POLICY customers_store_isolation_policy ON customers
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- Products table: Users can access rows where product belongs to their store
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
CREATE POLICY products_store_isolation_policy ON products
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- Variants table: Users can access rows where variant belongs to their store (via product)
ALTER TABLE variants ENABLE ROW LEVEL SECURITY;
CREATE POLICY variants_store_isolation_policy ON variants
    FOR ALL TO PUBLIC
    USING (product_id = ANY(
        SELECT id FROM products 
        WHERE store_id IN (
            SELECT id FROM stores 
            WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
        )
    ));

-- Orders table: Users can access rows where order belongs to their store
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
CREATE POLICY orders_store_isolation_policy ON orders
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- Events table: Users can access rows where event belongs to their store
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
CREATE POLICY events_store_isolation_policy ON events
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- AI Contexts table: Users can access rows where context belongs to their store
ALTER TABLE ai_contexts ENABLE ROW LEVEL SECURITY;
CREATE POLICY ai_contexts_store_isolation_policy ON ai_contexts
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- AI Decisions table: Users can access rows where decision belongs to their store (via context)
ALTER TABLE ai_decisions ENABLE ROW LEVEL SECURITY;
CREATE POLICY ai_decisions_store_isolation_policy ON ai_decisions
    FOR ALL TO PUBLIC
    USING (context_id = ANY(
        SELECT id FROM ai_contexts 
        WHERE store_id IN (
            SELECT id FROM stores 
            WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
        )
    ));

-- Fatigue State table: Users can access rows where fatigue state belongs to their store
ALTER TABLE fatigue_state ENABLE ROW LEVEL SECURITY;
CREATE POLICY fatigue_state_store_isolation_policy ON fatigue_state
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- Content Templates table: Users can access all templates (shared across tenant)
-- Or if you want per-store templates, uncomment the policy below:
-- ALTER TABLE content_templates ENABLE ROW LEVEL SECURITY;
-- CREATE POLICY content_templates_store_isolation_policy ON content_templates
--     FOR ALL TO PUBLIC
--     USING (store_id = ANY(
--         SELECT id FROM stores 
--         WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
--     ));

-- AI Generations table: Users can access rows where generation belongs to their store (via decision)
ALTER TABLE ai_generations ENABLE ROW LEVEL SECURITY;
CREATE POLICY ai_generations_store_isolation_policy ON ai_generations
    FOR ALL TO PUBLIC
    USING (decision_id = ANY(
        SELECT id FROM ai_decisions 
        WHERE store_id IN (
            SELECT id FROM stores 
            WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
        )
    ));

-- Messages table: Users can access rows where message belongs to their store
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY messages_store_isolation_policy ON messages
    FOR ALL TO PUBLIC
    USING (store_id = ANY(
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- Revenue Attributions table: Users can access rows where attribution belongs to their store
ALTER TABLE revenue_attributions ENABLE ROW LEVEL SECURITY;
CREATE POLICY revenue_attributions_store_isolation_policy ON revenue_attributions
    FOR ALL TO PUBLIC
    USING (order_id = ANY(
        SELECT id FROM orders 
        WHERE store_id IN (
            SELECT id FROM stores 
            WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
        )
    ));

-- Store Metrics Daily table: Users can access rows where metrics belong to their store
ALTER TABLE store_metrics_daily ENABLE ROW LEVEL SECURITY;
CREATE POLICY store_metrics_daily_store_isolation_policy ON store_metrics_daily
    FOR ALL TO PUBLIC
    USING (store_id IN (
        SELECT id FROM stores 
        WHERE tenant_id = current_setting('app.current_tenant_id')::UUID
    ));

-- Billing Events table: Users can access rows where billing event belongs to their tenant
ALTER TABLE billing_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY billing_events_tenant_isolation_policy ON billing_events
    FOR ALL TO PUBLIC
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

-- Schema validation
SELECT 
    table_name,
    column_name,
    data_type,
    is_nullable
FROM information_schema.columns 
WHERE table_name IN (
    'tenants', 'stores', 'customers', 'products', 'variants', 'orders', 
    'events', 'ai_contexts', 'ai_decisions', 'fatigue_state',
    'content_templates', 'ai_generations', 'messages',
    'revenue_attributions', 'store_metrics_daily', 'billing_events'
)
ORDER BY table_name, ordinal_position;