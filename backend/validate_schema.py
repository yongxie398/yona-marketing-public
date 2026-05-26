#!/usr/bin/env python3
"""
Validate that Supabase database columns match SQLAlchemy models.
"""

import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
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

print("Validating Database Schema Against SQLAlchemy Models")
print("=" * 70)

engine = create_engine(database_url, poolclass=NullPool)
inspector = inspect(engine)

# Import SQLAlchemy models
import sys
sys.path.insert(0, os.path.dirname(__file__))

from app.db import Base
from app.models.store_sqlalchemy import Store
from app.models.tenant_sqlalchemy import Tenant
from app.models.billing import (
    Plan, Subscription, Payment, UsageRecord, 
    Invoice, BillingEvent, StoreBillingSummary
)
from app.models.store_billing_quota import StoreBillingQuota
from app.models.system_flag import SystemFlag
from app.models.analytics import RevenueAttributionSQL

# Map models to tables
models_to_check = [
    ("stores", Store),
    ("tenants", Tenant),
    ("plans", Plan),
    ("subscriptions", Subscription),
    ("payments", Payment),
    ("usage_records", UsageRecord),
    ("invoices", Invoice),
    ("billing_events", BillingEvent),
    ("store_billing_summaries", StoreBillingSummary),
    ("store_billing_quotas", StoreBillingQuota),
    ("system_flags", SystemFlag),
    ("revenue_attributions", RevenueAttributionSQL),
]

def get_model_columns(model_class):
    """Get columns from SQLAlchemy model."""
    columns = {}
    for column in model_class.__table__.columns:
        columns[column.name] = {
            'type': str(column.type),
            'nullable': column.nullable,
            'default': column.default,
            'primary_key': column.primary_key,
        }
    return columns

def get_db_columns(table_name):
    """Get columns from database."""
    try:
        columns = inspector.get_columns(table_name)
        return {col['name']: col for col in columns}
    except Exception as e:
        return None

def compare_types(model_type, db_type):
    """Compare model type with database type."""
    model_type = model_type.lower()
    db_type = str(db_type).lower()
    
    # Normalize types
    if 'varchar' in model_type and 'varchar' in db_type:
        return True
    if 'uuid' in model_type and 'uuid' in db_type:
        return True
    if 'numeric' in model_type and ('numeric' in db_type or 'decimal' in db_type):
        return True
    if 'timestamp' in model_type and 'timestamp' in db_type:
        return True
    if 'boolean' in model_type and 'boolean' in db_type:
        return True
    if 'integer' in model_type and 'integer' in db_type:
        return True
    if 'text' in model_type and 'text' in db_type:
        return True
    if 'json' in model_type and 'json' in db_type:
        return True
    
    return model_type in db_type or db_type in model_type

all_valid = True

for table_name, model_class in models_to_check:
    print(f"\n📋 Checking table: {table_name}")
    print("-" * 70)
    
    db_columns = get_db_columns(table_name)
    if db_columns is None:
        print(f"  ❌ Table '{table_name}' not found in database!")
        all_valid = False
        continue
    
    model_columns = get_model_columns(model_class)
    
    # Check for missing columns in DB
    missing_in_db = set(model_columns.keys()) - set(db_columns.keys())
    if missing_in_db:
        print(f"  ❌ Columns missing in database:")
        for col in missing_in_db:
            print(f"      - {col} ({model_columns[col]['type']})")
        all_valid = False
    
    # Check for extra columns in DB
    extra_in_db = set(db_columns.keys()) - set(model_columns.keys())
    if extra_in_db:
        print(f"  ⚠️  Extra columns in database (not in model):")
        for col in extra_in_db:
            print(f"      - {col}")
    
    # Check column types
    type_mismatches = []
    for col_name in model_columns:
        if col_name in db_columns:
            model_type = model_columns[col_name]['type']
            db_type = db_columns[col_name]['type']
            if not compare_types(model_type, str(db_type)):
                type_mismatches.append((col_name, model_type, str(db_type)))
    
    if type_mismatches:
        print(f"  ⚠️  Type mismatches:")
        for col_name, model_type, db_type in type_mismatches:
            print(f"      - {col_name}: model={model_type}, db={db_type}")
    
    if not missing_in_db and not extra_in_db and not type_mismatches:
        print(f"  ✅ All columns match ({len(model_columns)} columns)")
    elif not missing_in_db:
        print(f"  ✅ All required columns present (with minor differences)")

print("\n" + "=" * 70)
if all_valid:
    print("✅ Schema validation PASSED - All tables and columns match!")
else:
    print("❌ Schema validation FAILED - Some issues found!")
print("=" * 70)
