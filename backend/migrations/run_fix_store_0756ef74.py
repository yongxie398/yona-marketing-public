import sys
import traceback
from uuid import UUID
from decimal import Decimal

print("=" * 70)
print("  MIGRATION: Fix store 0756ef74-3e16-45f0-93c1-8df9bd8b725e")
print("  (NOT changing plan_display_name - that's the store plan, not app plan)")
print("=" * 70)

import os
import json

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

print("\n=== BEFORE MIGRATION ===")

with engine.connect() as conn:
    print("\n--- STORES ---")
    rows = conn.execute(text(f"SELECT id,domain,paused,status,plan_display_name FROM stores WHERE id = '{STORE_ID}'")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n--- SUBSCRIPTIONS ---")
    rows = conn.execute(text(f"SELECT id,plan_id,status,shopify_status,cancelled_at,pending_cancellation,pending_downgrade FROM subscriptions WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

print("\n\n=== EXECUTING MIGRATION ===")

with engine.begin() as conn:
    try:
        print("\n[1] Fix subscription - set to active on Starter plan...")
        result = conn.execute(text(f"""
            UPDATE subscriptions
            SET 
                plan_id = (SELECT id FROM plans WHERE slug = 'starter'),
                status = 'active',
                shopify_status = 'ACTIVE',
                cancelled_at = NULL,
                pending_cancellation = FALSE,
                pending_cancellation_created_at = NULL,
                pending_downgrade = FALSE,
                pending_downgrade_plan_id = NULL,
                pending_downgrade_created_at = NULL,
                scheduled_plan_id = NULL,
                scheduled_change_date = NULL,
                current_period_start = NOW(),
                current_period_end = NOW() + INTERVAL '30 days',
                billing_cycle = 'monthly',
                updated_at = NOW()
            WHERE store_id = '{STORE_ID}'
              AND status IN ('failed', 'cancelled', 'pending')
        """))
        print(f"  Rows affected: {result.rowcount}")

        print("[2] Unpause store (NOT changing plan_display_name)...")
        result = conn.execute(text(f"""
            UPDATE stores
            SET paused = FALSE, updated_at = NOW()
            WHERE id = '{STORE_ID}'
        """))
        print(f"  Rows affected: {result.rowcount}")

        print("[3] Close open billing summaries...")
        result = conn.execute(text(f"""
            UPDATE store_billing_summaries
            SET status = 'closed', billing_period_end = NOW(), updated_at = NOW()
            WHERE store_id = '{STORE_ID}' AND status = 'open'
        """))
        print(f"  Rows affected: {result.rowcount}")

        print("[4] Create new billing summary with Starter params...")
        conn.execute(text(f"""
            INSERT INTO store_billing_summaries (
                store_id, billing_period_start, billing_period_end,
                total_recovered_revenue, free_tier_remaining, billable_revenue,
                calculated_fee, ai_messages_sent, ai_cost_incurred, emails_sent,
                status, first_month_free_active, fee_percentage, created_at, updated_at
            )
            SELECT 
                '{STORE_ID}'::uuid, NOW(), NOW() + INTERVAL '30 days',
                0.0, CASE WHEN p.has_free_tier THEN p.free_tier_amount ELSE 0.0 END,
                0.0, 0.0, 0, 0.0, 0, 'open', p.first_month_free,
                p.revenue_share_percentage, NOW(), NOW()
            FROM plans p WHERE p.slug = 'starter'
        """))
        print("  Done")

        print("[5] Reset billing quotas...")
        result = conn.execute(text(f"""
            UPDATE store_billing_quotas
            SET monthly_budget = (SELECT ai_budget_monthly FROM plans WHERE slug = 'starter'),
                current_monthly_spent = 0.0, current_monthly_recovered = 0.0,
                reset_date = NOW(), updated_at = NOW()
            WHERE store_id = '{STORE_ID}'
        """))
        print(f"  Rows affected: {result.rowcount}")

        print("\n*** MIGRATION COMMITTED ***")

    except Exception as e:
        print(f"\n*** MIGRATION FAILED: {e} ***")
        traceback.print_exc()
        raise

print("\n\n=== AFTER MIGRATION ===")

with engine.connect() as conn:
    print("\n--- STORES ---")
    rows = conn.execute(text(f"SELECT id,domain,paused,status,plan_display_name FROM stores WHERE id = '{STORE_ID}'")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n--- SUBSCRIPTIONS ---")
    rows = conn.execute(text(f"SELECT id,plan_id,status,shopify_status,cancelled_at,pending_cancellation,pending_downgrade FROM subscriptions WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n--- BILLING SUMMARIES (latest 3) ---")
    rows = conn.execute(text(f"SELECT id,status,free_tier_remaining,fee_percentage FROM store_billing_summaries WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC LIMIT 3")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

print("\n=== DONE ===")
