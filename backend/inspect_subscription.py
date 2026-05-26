"""
Inspect subscription status after resubscribing to Growth plan.
Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
"""
import asyncio
import os
import sys
from datetime import datetime
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
from app.models.billing import Plan
from app.models.store_sqlalchemy import Store
from app.services.shopify_billing_service import ShopifyBillingService

TEST_STORE_ID = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")


def print_section(title):
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80)


def print_subsection(title):
    print(f"\n--- {title} ---")


async def inspect_database_tables():
    """Query and display all relevant database tables."""
    print_section("DATABASE TABLE INSPECTION")
    
    with Session(engine) as session:
        # 1. Query store info
        store = session.query(Store).filter(Store.id == TEST_STORE_ID).first()
        print_subsection("Table: stores")
        if store:
            print(f"✅ Store Found:")
            print(f"   ID: {store.id}")
            print(f"   Domain: {store.domain}")
            print(f"   Name: {store.name}")
            print(f"   Onboarding Complete: {store.onboarding_complete}")
            print(f"   Onboarding Step: {store.onboarding_step}")
        else:
            print("❌ Store NOT found!")
        
        # 2. Query subscriptions using raw SQL to avoid column mismatch
        result = session.execute(
            text("""
                SELECT id, store_id, plan_id, shopify_subscription_id, 
                       shopify_recurring_charge_id, status, billing_cycle,
                       current_period_start, current_period_end,
                       cancelled_at, created_at, updated_at
                FROM subscriptions 
                WHERE store_id = :store_id 
                ORDER BY created_at DESC
            """),
            {"store_id": str(TEST_STORE_ID)}
        )
        subscriptions = result.fetchall()
        
        print_subsection("Table: subscriptions")
        print(f"Total subscriptions for store: {len(subscriptions)}")
        
        subscription_list = []
        for i, row in enumerate(subscriptions, 1):
            sub_dict = {
                "id": row[0],
                "store_id": row[1],
                "plan_id": row[2],
                "shopify_subscription_id": row[3],
                "shopify_recurring_charge_id": row[4],
                "status": row[5],
                "billing_cycle": row[6],
                "current_period_start": row[7],
                "current_period_end": row[8],
                "cancelled_at": row[9],
                "created_at": row[10],
                "updated_at": row[11]
            }
            subscription_list.append(sub_dict)
            
            print(f"\n   [{i}] Subscription Record:")
            print(f"       ID: {sub_dict['id']}")
            print(f"       Store ID: {sub_dict['store_id']}")
            print(f"       Plan ID: {sub_dict['plan_id']}")
            print(f"       Status: {sub_dict['status']}")
            print(f"       Shopify Subscription ID: {sub_dict['shopify_subscription_id']}")
            print(f"       Shopify Recurring Charge ID: {sub_dict['shopify_recurring_charge_id']}")
            print(f"       Billing Cycle: {sub_dict['billing_cycle']}")
            print(f"       Current Period Start: {sub_dict['current_period_start']}")
            print(f"       Current Period End: {sub_dict['current_period_end']}")
            print(f"       Created At: {sub_dict['created_at']}")
            print(f"       Updated At: {sub_dict['updated_at']}")
            print(f"       Cancelled At: {sub_dict['cancelled_at']}")
            
            # Get plan details
            plan = session.query(Plan).filter(Plan.id == sub_dict['plan_id']).first()
            if plan:
                print(f"       Plan Name: {plan.name}")
                print(f"       Plan Slug: {plan.slug}")
                print(f"       Plan Price: ${plan.price_monthly}/month")
                print(f"       Revenue Share: {plan.revenue_share_percentage}%")
        
        # 3. Query all plans
        plans = session.query(Plan).all()
        print_subsection("Table: plans")
        print(f"Total plans: {len(plans)}")
        for plan in plans:
            print(f"   - {plan.name} (slug: {plan.slug}): ${plan.price_monthly}/month, {plan.revenue_share_percentage}% revenue share")
        
        return subscription_list


async def verify_shopify_subscription(subscriptions):
    """Verify the active subscription in Shopify."""
    print_section("SHOPIFY APPSUBSCRIPTION VERIFICATION")
    
    if not subscriptions:
        print("❌ No subscriptions found to verify")
        return
    
    # Get the most recent subscription
    latest_sub = subscriptions[0]
    
    if latest_sub['status'] != "active":
        print(f"⚠️  Latest subscription status is '{latest_sub['status']}', not 'active'")
        print("   This may be normal if merchant hasn't confirmed yet")
    
    if not latest_sub['shopify_subscription_id']:
        print("❌ No Shopify Subscription ID stored")
        return
    
    try:
        print(f"Querying Shopify for subscription: {latest_sub['shopify_subscription_id']}")
        result = await ShopifyBillingService.get_app_subscription(TEST_STORE_ID)
        
        if result.get("success"):
            print("\n✅ Shopify AppSubscription Found:")
            print(f"   Subscription ID: {result.get('subscription_id')}")
            print(f"   Name: {result.get('name')}")
            print(f"   Status: {result.get('status')}")
            print(f"   Test Mode: {result.get('test')}")
            print(f"   Base Price: ${result.get('price')}")
            print(f"   Capped Amount: ${result.get('capped_amount')}")
            print(f"   Balance Used: ${result.get('balance_used')}")
            print(f"   Balance Remaining: ${result.get('balance_remaining')}")
            print(f"   Current Period End: {result.get('current_period_end')}")
            
            # Verify line items
            line_items = result.get('line_items', [])
            print(f"\n   Line Items ({len(line_items)}):")
            for i, item in enumerate(line_items, 1):
                pricing = item.get('plan', {}).get('pricingDetails', {})
                typename = pricing.get('__typename')
                print(f"       [{i}] Type: {typename}")
                if typename == "AppRecurringPricing":
                    price = pricing.get('price', {})
                    print(f"            Price: ${price.get('amount')} {price.get('currencyCode')}")
                elif typename == "AppUsagePricing":
                    capped = pricing.get('cappedAmount', {})
                    used = pricing.get('balanceUsed', {})
                    capped_amount = float(capped.get('amount', 0))
                    used_amount = float(used.get('amount', 0))
                    remaining = capped_amount - used_amount
                    print(f"            Capped Amount: ${capped.get('amount')} {capped.get('currencyCode')}")
                    print(f"            Balance Used: ${used.get('amount')} {used.get('currencyCode')}")
                    print(f"            Balance Remaining: ${remaining} {capped.get('currencyCode')}")
        else:
            print(f"\n⚠️  Could not retrieve Shopify subscription:")
            print(f"   Error: {result.get('error')}")
            
    except Exception as e:
        print(f"\n❌ Error verifying Shopify subscription: {e}")
        import traceback
        traceback.print_exc()


def print_summary(subscriptions):
    """Print a summary of verification results."""
    print_section("VERIFICATION SUMMARY")
    
    if not subscriptions:
        print("❌ NO SUBSCRIPTIONS FOUND")
        return
    
    latest = subscriptions[0]
    
    print("\n📊 Verification Checklist:")
    
    # Check 1: Store ID matches
    check1 = str(latest['store_id']) == str(TEST_STORE_ID)
    print(f"   [{'✅' if check1 else '❌'}] Store ID matches: {latest['store_id']}")
    
    # Check 2: Has Shopify Subscription ID
    check2 = bool(latest['shopify_subscription_id'])
    print(f"   [{'✅' if check2 else '❌'}] Has Shopify Subscription ID: {latest['shopify_subscription_id']}")
    
    # Check 3: Has Plan ID
    check3 = bool(latest['plan_id'])
    print(f"   [{'✅' if check3 else '❌'}] Has Plan ID: {latest['plan_id']}")
    
    # Check 4: Status is valid
    check4 = latest['status'] in ["active", "pending", "cancelled"]
    print(f"   [{'✅' if check4 else '❌'}] Status is valid: {latest['status']}")
    
    # Check 5: Has billing period
    check5 = bool(latest['current_period_start'] and latest['current_period_end'])
    print(f"   [{'✅' if check5 else '❌'}] Billing period set")
    print(f"       Start: {latest['current_period_start']}")
    print(f"       End: {latest['current_period_end']}")
    
    # Overall status
    all_passed = all([check1, check2, check3, check4, check5])
    print(f"\n   {'✅ ALL CHECKS PASSED' if all_passed else '⚠️  SOME CHECKS FAILED'}")
    
    # Growth plan specific checks
    with Session(engine) as session:
        plan = session.query(Plan).filter(Plan.id == latest['plan_id']).first()
        if plan and plan.slug == "growth":
            print("\n📈 Growth Plan Specific:")
            print(f"   ✅ Plan is Growth")
            print(f"   ✅ Monthly Price: ${plan.price_monthly}")
            print(f"   ✅ Revenue Share: {plan.revenue_share_percentage}%")
        elif plan:
            print(f"\n⚠️  Plan is '{plan.name}' (slug: {plan.slug}), not Growth")


async def main():
    print("=" * 80)
    print(" SUBSCRIPTION INSPECTION")
    print(f" Store ID: {TEST_STORE_ID}")
    print(f" Time: {datetime.now()}")
    print("=" * 80)
    
    subscriptions = await inspect_database_tables()
    await verify_shopify_subscription(subscriptions)
    print_summary(subscriptions)
    
    print("\n" + "=" * 80)
    print(" INSPECTION COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
