import sys
import traceback
from uuid import UUID

print("=" * 70)
print("  DIAGNOSTIC: Testing imports and database connection")
print("=" * 70)

try:
    print("\n[1/6] Testing basic imports...")
    import os
    import json
    print("  OK - sys, os, json imported")
except Exception as e:
    print(f"  FAILED: {e}")
    traceback.print_exc()
    sys.exit(1)

try:
    print("\n[2/6] Setting environment...")
    os.environ["DB_CONNECTION_MODE"] = "supabase-direct"
    print(f"  OK - DB_CONNECTION_MODE = {os.environ.get('DB_CONNECTION_MODE')}")
except Exception as e:
    print(f"  FAILED: {e}")
    traceback.print_exc()
    sys.exit(1)

try:
    print("\n[3/6] Loading dotenv...")
    from dotenv import load_dotenv
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env')
    print(f"  Loading .env from: {env_path}")
    load_dotenv(env_path)
    print("  OK - dotenv loaded")
except Exception as e:
    print(f"  FAILED: {e}")
    traceback.print_exc()
    sys.exit(1)

try:
    print("\n[4/6] Importing settings...")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    from app.core.config import settings
    print(f"  OK - settings imported")
    print(f"  SUPABASE_DB_HOST: {settings.SUPABASE_DB_HOST}")
    print(f"  SUPABASE_DB_USER: {settings.SUPABASE_DB_USER}")
    print(f"  SUPABASE_DB_NAME: {settings.SUPABASE_DB_NAME}")
    print(f"  DB_CONNECTION_MODE: {settings.DB_CONNECTION_MODE}")
except Exception as e:
    print(f"  FAILED: {e}")
    traceback.print_exc()
    sys.exit(1)

try:
    print("\n[5/6] Creating database engine...")
    from sqlalchemy import create_engine, text
    db_url = f"postgresql://{settings.SUPABASE_DB_USER}:{settings.SUPABASE_DB_PASSWORD}@{settings.SUPABASE_DB_HOST}:5432/{settings.SUPABASE_DB_NAME}?sslmode=require"
    print(f"  Connection URL: postgresql://{settings.SUPABASE_DB_USER}:***@{settings.SUPABASE_DB_HOST}:5432/{settings.SUPABASE_DB_NAME}")
    engine = create_engine(db_url, connect_args={"sslmode": "require", "connect_timeout": 10})
    print("  OK - engine created")
except Exception as e:
    print(f"  FAILED: {e}")
    traceback.print_exc()
    sys.exit(1)

try:
    print("\n[6/6] Testing database connection...")
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1 as test")).fetchone()
        print(f"  OK - Query result: {result}")
except Exception as e:
    print(f"  FAILED: {e}")
    traceback.print_exc()
    sys.exit(1)

print("\n" + "=" * 70)
print("  ALL TESTS PASSED!")
print("=" * 70)

STORE_ID = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'

print(f"\n\nQuerying store {STORE_ID}...")

def ser(row):
    r = {}
    for k, v in row._mapping.items():
        if v is None:
            r[k] = None
        elif isinstance(v, UUID):
            r[k] = str(v)
        elif hasattr(v, 'isoformat'):
            r[k] = v.isoformat()
        elif isinstance(v, (bytes, memoryview)):
            r[k] = '<bin>'
        else:
            r[k] = v
    return r

try:
    with engine.connect() as conn:
        print("\n--- STORES ---")
        rows = conn.execute(text(f"SELECT id,tenant_id,domain,paused,status,plan_display_name FROM stores WHERE id = '{STORE_ID}'")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
        if not rows:
            print("  No rows found!")

        print("\n--- TENANTS ---")
        rows = conn.execute(text(f"SELECT t.id,t.name,t.plan,t.status FROM tenants t JOIN stores s ON s.tenant_id = t.id WHERE s.id = '{STORE_ID}'")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))

        print("\n--- SUBSCRIPTIONS ---")
        rows = conn.execute(text(f"SELECT id,plan_id,status,shopify_status,cancelled_at,pending_cancellation,pending_downgrade,current_period_start,current_period_end FROM subscriptions WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))

        print("\n--- PLANS ---")
        rows = conn.execute(text("SELECT id,name,slug,price_monthly,revenue_share_percentage,free_tier_amount FROM plans WHERE slug IN ('starter', 'growth')")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))

        print("\n--- BILLING SUMMARIES ---")
        rows = conn.execute(text(f"SELECT id,status,free_tier_remaining,fee_percentage FROM store_billing_summaries WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC LIMIT 3")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))

        print("\n--- BILLING QUOTAS ---")
        rows = conn.execute(text(f"SELECT id,monthly_budget,current_monthly_spent FROM store_billing_quotas WHERE store_id = '{STORE_ID}'")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))

except Exception as e:
    print(f"QUERY FAILED: {e}")
    traceback.print_exc()

print("\nDone!")
