import sys
import traceback
from uuid import UUID
from decimal import Decimal

print("=" * 70)
print("  INSPECTION: Store 0756ef74-3e16-45f0-93c1-8df9bd8b725e")
print("  After 'Subscribe to Starter' action")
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

issues = []

with engine.connect() as conn:
    print("\n" + "=" * 60)
    print("  STORES")
    print("=" * 60)
    rows = conn.execute(text(f"SELECT id,tenant_id,domain,paused,status,plan_display_name,myshopify_domain FROM stores WHERE id = '{STORE_ID}'")).fetchall()
    store = rows[0] if rows else None
    for r in rows:
        print(json.dumps(ser(r), indent=2))
    
    if store:
        if store.paused == True:
            issues.append("CRITICAL: stores.paused = true (should be false)")
    
    tenant_id = str(store.tenant_id) if store else None

    print("\n" + "=" * 60)
    print("  TENANTS")
    print("=" * 60)
    rows = conn.execute(text(f"SELECT id,name,plan,status FROM tenants WHERE id = '{tenant_id}'")).fetchall()
    tenant = rows[0] if rows else None
    for r in rows:
        print(json.dumps(ser(r), indent=2))
    
    if tenant:
        if tenant.plan != 'starter':
            issues.append(f"CRITICAL: tenants.plan = '{tenant.plan}' (should be 'starter')")

    print("\n" + "=" * 60)
    print("  SUBSCRIPTIONS")
    print("=" * 60)
    rows = conn.execute(text(f"""
        SELECT id,plan_id,shopify_subscription_id,shopify_recurring_charge_id,
               status,shopify_status,cancelled_at,pending_cancellation,pending_cancellation_created_at,
               pending_downgrade,pending_downgrade_plan_id,pending_downgrade_created_at,
               current_period_start,current_period_end,billing_cycle,
               scheduled_plan_id,scheduled_change_date,created_at,updated_at
        FROM subscriptions WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC
    """)).fetchall()
    sub = rows[0] if rows else None
    for r in rows:
        print(json.dumps(ser(r), indent=2))
    
    starter_plan = conn.execute(text("SELECT id FROM plans WHERE slug = 'starter'")).fetchone()
    starter_plan_id = str(starter_plan.id) if starter_plan else None
    
    if sub:
        if sub.status != 'active':
            issues.append(f"CRITICAL: subscriptions.status = '{sub.status}' (should be 'active')")
        if sub.shopify_status != 'ACTIVE':
            issues.append(f"HIGH: subscriptions.shopify_status = '{sub.shopify_status}' (should be 'ACTIVE')")
        if sub.cancelled_at is not None:
            issues.append(f"CRITICAL: subscriptions.cancelled_at = {sub.cancelled_at} (should be NULL)")
        if sub.pending_cancellation == True:
            issues.append(f"HIGH: subscriptions.pending_cancellation = true (should be false)")
        if sub.pending_downgrade == True:
            issues.append(f"HIGH: subscriptions.pending_downgrade = true (should be false)")
        if sub.pending_downgrade_plan_id is not None:
            issues.append(f"HIGH: subscriptions.pending_downgrade_plan_id is set (should be NULL)")
        if sub.scheduled_plan_id is not None:
            issues.append(f"MEDIUM: subscriptions.scheduled_plan_id is set (should be NULL)")
        if starter_plan_id and str(sub.plan_id) != starter_plan_id:
            issues.append(f"CRITICAL: subscriptions.plan_id = '{sub.plan_id}' (should be Starter plan '{starter_plan_id}')")

    print("\n" + "=" * 60)
    print("  PLANS (Starter & Growth)")
    print("=" * 60)
    rows = conn.execute(text("SELECT id,name,slug,price_monthly,revenue_share_percentage,has_free_tier,free_tier_amount,ai_budget_monthly FROM plans WHERE slug IN ('starter', 'growth')")).fetchall()
    starter_plan_full = next((r for r in rows if r.slug == 'starter'), None)
    for r in rows:
        print(json.dumps(ser(r), indent=2))

    print("\n" + "=" * 60)
    print("  BILLING SUMMARIES (latest 5)")
    print("=" * 60)
    rows = conn.execute(text(f"""
        SELECT id,status,billing_period_start,billing_period_end,
               total_recovered_revenue,free_tier_remaining,billable_revenue,
               calculated_fee,fee_percentage,first_month_free_active,created_at
        FROM store_billing_summaries WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC LIMIT 5
    """)).fetchall()
    open_summaries = [r for r in rows if r.status == 'open']
    for r in rows:
        print(json.dumps(ser(r), indent=2))
    
    if len(open_summaries) == 0:
        issues.append("HIGH: No open billing summary found")
    elif len(open_summaries) > 1:
        issues.append(f"HIGH: Multiple open billing summaries ({len(open_summaries)})")
    else:
        s = open_summaries[0]
        if starter_plan_full:
            if float(s.fee_percentage) != float(starter_plan_full.revenue_share_percentage):
                issues.append(f"HIGH: Open summary fee_percentage = {s.fee_percentage} (should be {starter_plan_full.revenue_share_percentage})")
            if starter_plan_full.has_free_tier and float(s.free_tier_remaining) != float(starter_plan_full.free_tier_amount):
                issues.append(f"MEDIUM: Open summary free_tier_remaining = {s.free_tier_remaining} (should be {starter_plan_full.free_tier_amount})")

    print("\n" + "=" * 60)
    print("  BILLING QUOTAS")
    print("=" * 60)
    rows = conn.execute(text(f"SELECT id,monthly_budget,current_monthly_spent,current_monthly_recovered,reset_date FROM store_billing_quotas WHERE store_id = '{STORE_ID}'")).fetchall()
    quota = rows[0] if rows else None
    for r in rows:
        print(json.dumps(ser(r), indent=2))
    
    if quota and starter_plan_full:
        if float(quota.monthly_budget) != float(starter_plan_full.ai_budget_monthly):
            issues.append(f"MEDIUM: billing_quotas.monthly_budget = {quota.monthly_budget} (should be {starter_plan_full.ai_budget_monthly})")

    print("\n" + "=" * 60)
    print("  CANCELLATION REQUESTS (latest 3)")
    print("=" * 60)
    rows = conn.execute(text(f"SELECT id,status,reason_category,retention_offer_accepted,retention_offer_type,created_at,processed_at FROM cancellation_requests WHERE store_id = '{STORE_ID}' ORDER BY created_at DESC LIMIT 3")).fetchall()
    for r in rows:
        print(json.dumps(ser(r), indent=2))

print("\n" + "=" * 70)
print("  ISSUE CHECK")
print("=" * 70)

if not issues:
    print("\n  ✅ No issues found! All checks passed.")
else:
    print(f"\n  ❌ Found {len(issues)} issue(s):\n")
    for issue in issues:
        print(f"    - {issue}")

print("\n" + "=" * 70)
print("  DONE")
print("=" * 70)
