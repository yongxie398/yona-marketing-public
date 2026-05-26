#!/usr/bin/env python3
"""
Check database for store_id 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
to investigate why resume didn't trigger Shopify confirmation page.
"""

import asyncio
import sys
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

# Database connection
DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"

STORE_ID = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'

def check_store():
    engine = create_engine(DATABASE_URL)
    
    with Session(engine) as session:
        print("=" * 80)
        print(f"INVESTIGATING STORE: {STORE_ID}")
        print("=" * 80)
        
        # 1. Check store record
        print("\n📋 STORE RECORD:")
        print("-" * 40)
        store_result = session.execute(text("""
            SELECT id, domain, myshopify_domain, paused, status
            FROM stores 
            WHERE id = :store_id
        """), {"store_id": STORE_ID})
        store = store_result.fetchone()
        
        if not store:
            print(f"❌ Store NOT FOUND!")
            return
        
        print(f"  ID: {store[0]}")
        print(f"  Domain: {store[1]}")
        print(f"  MyShopify Domain: {store[2]}")
        print(f"  Paused: {store[3]}")
        print(f"  Status: {store[4]}")
        
        # 2. Check subscription record
        print("\n📋 SUBSCRIPTION RECORD:")
        print("-" * 40)
        sub_result = session.execute(text("""
            SELECT id, store_id, plan_id, status, pause_start, pause_end, 
                   shopify_subscription_id, current_period_start, current_period_end
            FROM subscriptions 
            WHERE store_id = :store_id
            ORDER BY created_at DESC
            LIMIT 1
        """), {"store_id": STORE_ID})
        subscription = sub_result.fetchone()
        
        if not subscription:
            print(f"❌ No subscription found for this store!")
        else:
            print(f"  ID: {subscription[0]}")
            print(f"  Store ID: {subscription[1]}")
            print(f"  Plan ID: {subscription[2]}")
            print(f"  Status: {subscription[3]}")
            print(f"  Pause Start: {subscription[4]}")
            print(f"  Pause End: {subscription[5]}")
            print(f"  Shopify Subscription ID: {subscription[6]}")
            print(f"  Current Period Start: {subscription[7]}")
            print(f"  Current Period End: {subscription[8]}")
            
            # Check if subscription is actually paused
            if subscription[3] != 'paused':
                print(f"\n⚠️  WARNING: Subscription status is '{subscription[3]}', not 'paused'!")
                print(f"   This means the subscription was already resumed or was never paused.")
        
        # 3. Check plan details
        plan_id = subscription[2] if subscription else None
        if plan_id:
            print(f"\n📋 PLAN DETAILS (Plan ID: {plan_id}):")
            print("-" * 40)
            plan_result = session.execute(text("""
                SELECT id, name, slug, price_monthly, revenue_share_percentage
                FROM plans 
                WHERE id = :plan_id
            """), {"plan_id": plan_id})
            plan = plan_result.fetchone()
            
            if not plan:
                print(f"❌ Plan NOT FOUND! This would cause resume to fail.")
            else:
                print(f"  ID: {plan[0]}")
                print(f"  Name: {plan[1]}")
                print(f"  Slug: {plan[2]}")
                print(f"  Price Monthly: ${plan[3]}")
                print(f"  Revenue Share: {plan[4]}%")
        else:
            print(f"\n❌ No plan_id found in subscription!")
        
        # 4. Check recent activity logs
        print("\n📋 RECENT ACTIVITY LOGS:")
        print("-" * 40)
        try:
            logs_result = session.execute(text("""
                SELECT id, event_type, details, created_at
                FROM activity_logs 
                WHERE store_id = :store_id
                AND (event_type LIKE '%subscription%' OR event_type LIKE '%pause%' OR event_type LIKE '%resume%')
                ORDER BY created_at DESC
                LIMIT 10
            """), {"store_id": STORE_ID})
            logs = logs_result.fetchall()
            
            if not logs:
                print("  No relevant activity logs found.")
            else:
                for log in logs:
                    print(f"  [{log[3]}] {log[1]}: {log[2]}")
        except Exception as e:
            print(f"  (activity_logs table error: {e})")
        
        # 5. Check for any billing errors or issues
        print("\n📋 BILLING/SHOPIFY RELATED DATA:")
        print("-" * 40)
        
        # Check shopify_billing_records if exists
        try:
            billing_result = session.execute(text("""
                SELECT id, shopify_charge_id, status, created_at
                FROM shopify_billing_records 
                WHERE store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 5
            """), {"store_id": STORE_ID})
            billing_records = billing_result.fetchall()
            
            if billing_records:
                for record in billing_records:
                    print(f"  [{record[3]}] Charge ID: {record[1]}, Status: {record[2]}")
            else:
                print("  No Shopify billing records found.")
        except Exception as e:
            print(f"  (shopify_billing_records table may not exist: {e})")
        
        # Summary
        print("\n" + "=" * 80)
        print("SUMMARY:")
        print("=" * 80)
        
        issues = []
        
        if not store:
            issues.append("Store record does not exist")
        elif not store[2] and not store[1]:  # No myshopify_domain and no domain
            issues.append("Store has no myshopify_domain or domain set")
            
        if not subscription:
            issues.append("No subscription record found")
        elif subscription[3] != 'paused':
            issues.append(f"Subscription status is '{subscription[3]}' (not 'paused')")
        elif not subscription[2]:  # No plan_id
            issues.append("Subscription has no plan_id")
            
        if plan_id:
            if not plan:
                issues.append(f"Plan {plan_id} does not exist in plans table")
        else:
            issues.append("No plan_id associated with subscription")
        
        if issues:
            print("\n❌ ISSUES FOUND:")
            for issue in issues:
                print(f"   - {issue}")
            print("\nThese issues would prevent the Shopify confirmation page from being shown.")
        else:
            print("\n✅ No obvious data issues found.")
            print("The problem may be in the Shopify API call or billing service logic.")
            print("Check backend logs for errors from ShopifyBillingService.create_app_subscription()")
        
        print("\n" + "=" * 80)

if __name__ == "__main__":
    check_store()
