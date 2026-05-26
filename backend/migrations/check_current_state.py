import sys, os, json, traceback
from uuid import UUID
from decimal import Decimal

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
        if v is None:
            r[k] = None
        elif isinstance(v, UUID):
            r[k] = str(v)
        elif isinstance(v, Decimal):
            r[k] = float(v)
        elif hasattr(v, 'isoformat'):
            r[k] = v.isoformat()
        elif isinstance(v, (bytes, memoryview)):
            r[k] = '<bin>'
        else:
            r[k] = v
    return r

with engine.connect() as conn:
    print("=== SUBSCRIPTIONS ===")
    rows = conn.execute(text(f"""
        SELECT id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
               status, shopify_status, cancelled_at, pending_cancellation, pending_downgrade,
               current_period_start, current_period_end, billing_cycle, created_at, updated_at
        FROM subscriptions WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC
    """)).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n=== STORES ===")
    rows = conn.execute(text(f"SELECT id, domain, paused, status FROM stores WHERE id = '{STORE_ID}'")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n=== TENANTS ===")
    rows = conn.execute(text(f"SELECT t.id, t.plan, t.status FROM tenants t JOIN stores s ON s.tenant_id = t.id WHERE s.id = '{STORE_ID}'")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n=== PLANS ===")
    rows = conn.execute(text("SELECT id, name, slug, first_month_free FROM plans WHERE slug IN ('starter', 'growth')")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))
