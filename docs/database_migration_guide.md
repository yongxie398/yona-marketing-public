# Database Migration Guide: MVP to PRD-Compliant Schema

## Overview

This guide outlines the migration path from the simplified MVP schema to the PRD-compliant database design that properly supports the AI Revenue Agent architecture.

## Key Differences

| Aspect | MVP Schema | PRD Schema |
|--------|------------|------------|
| Multi-tenancy | Single `accounts` table | Separate `tenants` and `stores` tables |
| Identity Management | Account-based | Store + external ID composite keys |
| AI Agent Support | Generic campaigns | Purpose-built AI context/decision tables |
| Revenue Attribution | Derived calculations | First-class attribution table |
| Explainability | Limited logging | Full AI context and decision tracking |

## Migration Steps

### Phase 1: Schema Preparation

1. **Backup existing data**
```bash
pg_dump -h localhost -U username -d yona_marketing > backup_before_migration.sql
```

2. **Deploy new PRD schema alongside existing**
```bash
psql -d yona_marketing -f prd_database_schema.sql
```

### Phase 2: Data Migration

#### Migrate Accounts → Tenants + Stores
```sql
-- Create tenants from accounts
INSERT INTO tenants (id, name, plan, status, created_at)
SELECT 
    uuid_generate_v4(),
    shop_domain,
    plan,
    status,
    created_at
FROM accounts;

-- Create stores linked to tenants
INSERT INTO stores (id, tenant_id, platform_store_id, domain, brand_tone, ai_status, installed_at)
SELECT 
    uuid_generate_v4(),
    t.id,
    a.shop_domain,
    a.shop_domain,
    'friendly',
    'active',
    a.created_at
FROM accounts a
JOIN tenants t ON t.name = a.shop_domain;
```

#### Migrate Customers
```sql
INSERT INTO customers (id, store_id, external_customer_id, email, first_name, last_name, marketing_opt_in, created_at)
SELECT 
    uuid_generate_v4(),
    s.id,
    c.shopify_customer_id,
    c.email,
    c.first_name,
    c.last_name,
    c.accepts_marketing,
    c.created_at
FROM customers c  -- old table
JOIN accounts a ON c.account_id = a.id
JOIN stores s ON s.platform_store_id = a.shop_domain;
```

#### Migrate Products
```sql
INSERT INTO products (id, store_id, external_product_id, title, category, price, margin_estimate, status)
SELECT 
    uuid_generate_v4(),
    s.id,
    p.shopify_product_id,
    p.title,
    p.product_type,
    p.price_min,
    50.00,  -- Default margin estimate
    p.status
FROM products p  -- old table
JOIN accounts a ON p.account_id = a.id
JOIN stores s ON s.platform_store_id = a.shop_domain;
```

#### Migrate Orders
```sql
INSERT INTO orders (id, store_id, customer_id, external_order_id, total_amount, currency, ordered_at)
SELECT 
    uuid_generate_v4(),
    s.id,
    c.id,
    o.shopify_order_id,
    o.total_price,
    o.currency,
    o.created_at
FROM orders o  -- old table
JOIN accounts a ON o.account_id = a.id
JOIN stores s ON s.platform_store_id = a.shop_domain
LEFT JOIN customers c_new ON c_new.external_customer_id = o.customer_id::text
LEFT JOIN customers c_old ON o.customer_id = c_old.id;
```

### Phase 3: Application Code Updates

#### Update Database Service Layer
Modify `database_service.py` to use new table structure:

```python
# Old approach
def get_customers(account_id):
    return db.query(Customer).filter(Customer.account_id == account_id).all()

# New approach  
def get_customers(store_id):
    return db.query(Customer).filter(Customer.store_id == store_id).all()
```

#### Update Model References
Update all foreign key references from `account_id` to `tenant_id`/`store_id`:

```python
# Old models
class Customer(Base):
    account_id = Column(Integer, ForeignKey('accounts.id'))

# New models  
class Customer(Base):
    store_id = Column(UUID, ForeignKey('stores.id'))
```

### Phase 4: Feature Implementation

#### Enable AI Agent Tables
The new schema includes tables ready for AI agent implementation:
- `events` - Capture behavioral data
- `ai_contexts` - Store decision contexts
- `ai_decisions` - Track autonomous judgments
- `fatigue_state` - Enforce guardrails
- `revenue_attributions` - Track revenue impact

#### Update Template System
Replace generic templates with campaign-type specific content templates:
```sql
-- Migrate existing email templates to content templates
INSERT INTO content_templates (campaign_type, subject_tpl, body_tpl)
SELECT 
    CASE 
        WHEN name ILIKE '%cart%' THEN 'cart_abandonment'
        WHEN name ILIKE '%welcome%' THEN 'welcome'
        WHEN name ILIKE '%follow%' THEN 'post_purchase'
        ELSE 'general'
    END,
    subject,
    content
FROM templates 
WHERE type = 'email';
```

### Phase 5: Validation & Testing

#### Verify Data Integrity
```sql
-- Check migrated data counts
SELECT 'Tenants', COUNT(*) FROM tenants
UNION ALL
SELECT 'Stores', COUNT(*) FROM stores  
UNION ALL
SELECT 'Customers', COUNT(*) FROM customers
UNION ALL
SELECT 'Products', COUNT(*) FROM products
UNION ALL
SELECT 'Orders', COUNT(*) FROM orders;
```

#### Test Core Flows
1. Customer lookup by store
2. Product retrieval by store  
3. Order attribution
4. Template rendering with new structure

## Rollback Plan

If issues arise, rollback using the backup:
```bash
dropdb yona_marketing
createdb yona_marketing
psql -d yona_marketing -f backup_before_migration.sql
```

## Timeline Estimate

- **Phase 1**: 2 hours (schema deployment)
- **Phase 2**: 4-6 hours (data migration)  
- **Phase 3**: 8-12 hours (code updates)
- **Phase 4**: 6-8 hours (feature implementation)
- **Phase 5**: 4-6 hours (testing/validation)

**Total**: 24-34 hours for complete migration

## Benefits of Migration

✅ **PRD Alignment**: Proper multi-tenancy and store separation
✅ **AI-Ready**: Purpose-built tables for autonomous agent  
✅ **Revenue Tracking**: First-class attribution capabilities
✅ **Scalability**: Clean separation of concerns
✅ **Maintainability**: Clear data relationships and ownership

The migration transforms the system from a generic marketing tool into a true AI Revenue Agent with proper architectural foundations.