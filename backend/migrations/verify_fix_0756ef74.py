import sys, os, json
from datetime import datetime, timezone

os.environ["DB_CONNECTION_MODE"] = "supabase-direct"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))

from app.core.config import settings
from sqlalchemy import create_engine, text

STORE_ID = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'

db_url = f"postgresql://{settings.SUPABASE_DB_USER}:{settings.SUPABASE_DB_PASSWORD}@{settings.SUPABASE_DB_HOST}:5432/{settings.SUPABASE_DB_NAME}?sslmode=require"
engine = create_engine(db_url, connect_args={"sslmode": "require", "connect_timeout": 10})

def ser(row):
    r = {}
    for k, v in row._mapping.items():
        if hasattr(v, 'isoformat'):
            r[k] = v.isoformat()
        elif isinstance(v, (bytes, memoryview)):
            r[k] = '<bin>'
        else:
            r[k] = v
    return r

print("=" * 70)
print(f"  VERIFICATION: Store {STORE_ID}")
print("=" * 70)

with engine.connect() as conn:
    print("\n--- STORES ---")
    try:
        rows = conn.execute(text(f"SELECT id,tenant_id,domain,paused,status,plan_display_name FROM stores WHERE id = '{STORE_ID}'")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- TENANTS ---")
    try:
        rows = conn.execute(text(f"SELECT t.id,t.name,t.plan,t.status FROM tenants t JOIN stores s ON s.tenant_id = t.id WHERE s.id = '{STORE_ID}'")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- SUBSCRIPTIONS ---")
    try:
        rows = conn.execute(text(f"SELECT id,plan_id,status,shopify_status,cancelled_at,pending_cancellation,pending_downgrade,current_period_start,current_period_end FROM subscriptions WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- PLANS (Starter & Growth) ---")
    try:
        rows = conn.execute(text("SELECT id,name,slug,price_monthly,revenue_share_percentage,free_tier_amount FROM plans WHERE slug IN ('starter', 'growth')")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- BILLING SUMMARIES ---")
    try:
        rows = conn.execute(text(f"SELECT id,status,free_tier_remaining,fee_percentage,first_month_free_active,billing_period_start,billing_period_end FROM store_billing_summaries WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC LIMIT 3")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- BILLING QUOTAS ---")
    try:
        rows = conn.execute(text(f"SELECT id,monthly_budget,current_monthly_spent,reset_date FROM store_billing_quotas WHERE store_id = '{STORE_ID}'")).fetchall()
        for r in rows:
            print(json.dumps(ser(r), indent=2))
    except Exception as e:
        print(f"ERROR: {e}")

print("\n" + "=" * 70)
print("Done!")
