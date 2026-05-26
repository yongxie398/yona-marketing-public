#!/usr/bin/env python3
"""
Create billing tables directly in Supabase.
"""

import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

# Load environment variables
load_dotenv()

# Build connection string
user = os.getenv("SUPABASE_DB_USER")
password = os.getenv("SUPABASE_DB_PASSWORD")
host = os.getenv("SUPABASE_DB_HOST")
port = os.getenv("SUPABASE_DB_PORT", "6543")
dbname = os.getenv("SUPABASE_DB_NAME", "postgres")

database_url = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}?sslmode=require"

print("Creating Billing Tables in Supabase")
print("=" * 60)

engine = create_engine(database_url, poolclass=NullPool, isolation_level="AUTOCOMMIT")

tables_to_create = [
    ("plans", """
        CREATE TABLE IF NOT EXISTS plans (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(100) NOT NULL,
            slug VARCHAR(100) UNIQUE NOT NULL,
            description TEXT,
            price_monthly NUMERIC(10, 2) DEFAULT 0,
            revenue_share_percentage NUMERIC(5, 2) NOT NULL,
            first_month_free BOOLEAN DEFAULT FALSE,
            is_active BOOLEAN DEFAULT TRUE,
            is_recommended BOOLEAN DEFAULT FALSE,
            features TEXT,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
    ("subscriptions", """
        CREATE TABLE IF NOT EXISTS subscriptions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id UUID NOT NULL,
            plan_id UUID NOT NULL,
            shopify_subscription_id VARCHAR(255),
            shopify_recurring_charge_id VARCHAR(255),
            status VARCHAR(20) DEFAULT 'active',
            billing_cycle VARCHAR(20) DEFAULT 'monthly',
            current_period_start TIMESTAMP WITHOUT TIME ZONE,
            current_period_end TIMESTAMP WITHOUT TIME ZONE,
            cancelled_at TIMESTAMP WITHOUT TIME ZONE,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
    ("payments", """
        CREATE TABLE IF NOT EXISTS payments (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id UUID NOT NULL,
            subscription_id UUID NOT NULL,
            shopify_payment_id VARCHAR(255),
            amount NUMERIC(10, 2) NOT NULL,
            currency VARCHAR(3) DEFAULT 'USD',
            status VARCHAR(20) DEFAULT 'pending',
            payment_type VARCHAR(20),
            processed_at TIMESTAMP WITHOUT TIME ZONE,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
    ("invoices", """
        CREATE TABLE IF NOT EXISTS invoices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id UUID NOT NULL,
            subscription_id UUID,
            shopify_usage_charge_id VARCHAR(255),
            shopify_recurring_charge_id VARCHAR(255),
            shopify_billing_on TIMESTAMP WITHOUT TIME ZONE,
            number VARCHAR(50) UNIQUE NOT NULL,
            status VARCHAR(20) DEFAULT 'pending',
            amount NUMERIC(10, 2) NOT NULL,
            currency VARCHAR(3) DEFAULT 'USD',
            description TEXT,
            order_reference VARCHAR(255),
            recovered_amount NUMERIC(12, 2),
            fee_percentage NUMERIC(5, 2),
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
    ("store_billing_summaries", """
        CREATE TABLE IF NOT EXISTS store_billing_summaries (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id UUID NOT NULL,
            billing_period_start TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            billing_period_end TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            total_recovered_revenue NUMERIC(12, 2) DEFAULT 0,
            free_tier_remaining NUMERIC(12, 2) DEFAULT 200,
            billable_revenue NUMERIC(12, 2) DEFAULT 0,
            calculated_fee NUMERIC(12, 2) DEFAULT 0,
            ai_messages_sent INTEGER DEFAULT 0,
            ai_cost_incurred NUMERIC(10, 2) DEFAULT 0,
            emails_sent INTEGER DEFAULT 0,
            status VARCHAR(20) DEFAULT 'open',
            invoice_id UUID,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
    ("store_billing_quotas", """
        CREATE TABLE IF NOT EXISTS store_billing_quotas (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id UUID NOT NULL,
            monthly_budget NUMERIC(10, 2) DEFAULT 10.00,
            current_monthly_spent NUMERIC(10, 2) DEFAULT 0,
            current_monthly_recovered NUMERIC(12, 2) DEFAULT 0,
            reset_date TIMESTAMP WITHOUT TIME ZONE,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
    ("platform_safety_settings", """
        CREATE TABLE IF NOT EXISTS platform_safety_settings (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            platform VARCHAR(50) NOT NULL,
            setting_key VARCHAR(100) NOT NULL,
            setting_value TEXT,
            is_enabled BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
        );
    """),
]

indexes_to_create = [
    "CREATE INDEX IF NOT EXISTS idx_subscriptions_store_id ON subscriptions(store_id);",
    "CREATE INDEX IF NOT EXISTS idx_invoices_store_id ON invoices(store_id);",
    "CREATE INDEX IF NOT EXISTS idx_payments_store_id ON payments(store_id);",
]

try:
    with engine.connect() as connection:
        # Create tables
        for table_name, sql in tables_to_create:
            print(f"\nCreating table: {table_name}")
            try:
                connection.execute(text(sql))
                print(f"  ✅ {table_name} created successfully")
            except Exception as e:
                print(f"  ⚠️ {table_name}: {e}")
        
        # Create indexes
        print("\n\nCreating indexes...")
        for sql in indexes_to_create:
            try:
                connection.execute(text(sql))
                print(f"  ✅ Index created")
            except Exception as e:
                print(f"  ⚠️ Index: {e}")
        
        print("\n" + "=" * 60)
        print("✅ Billing tables setup complete!")
        
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()
