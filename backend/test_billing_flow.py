"""
Test script for billing flow verification.

This script:
1. Queries current subscription state for the store
2. Removes existing subscription if present
3. Creates a new Growth plan subscription
4. Verifies the AppSubscription in Shopify
5. Queries all affected tables to verify expectations

Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
"""
import asyncio
import os
import sys
from datetime import datetime
from uuid import UUID

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import engine
from app.models.billing import Plan, Subscription
from app.models.store_sqlalchemy import Store
from app.services.billing_service import BillingService
from app.services.shopify_billing_service import ShopifyBillingService

# Test store ID
TEST_STORE_ID = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")


def print_section(title):
    """Print a formatted section header."""
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80)


def print_subsection(title):
    """Print a formatted subsection header."""
    print(f"\n--- {title} ---")


def print_table_result(table_name, records, expected_count=None):
    """Print table query results."""
    print(f"\n📊 Table: {table_name}")
    count = len(records)
    if expected_count is not None:
        status = "✅ PASS" if count == expected_count else f"❌ FAIL (expected {expected_count})"
        print(f"   Records: {count} {status}")
    else:
        print(f"   Records: {count}")
    
    for i, record in enumerate(records[:5], 1):  # Show first 5 records
        print(f"   [{i}] {record}")
    if len(records) > 5:
        print(f"   ... and {len(records) - 5} more records")


async def step_1_query_current_state():
    """Step 1: Query current subscription state for the store."""
    print_section("STEP 1: Query Current State")
    
    with Session(engine) as session:
        # Query store info
        store = session.query(Store).filter(Store.id == TEST_STORE_ID).first()
        if store:
            print_subsection("Store Information")
            print(f"   Store ID: {store.id}")
            print(f"   Domain: {store.domain}")
            print(f"   Name: {store.name}")
            print(f"   Onboarding Complete: {store.onboarding_complete}")
            print(f"   Onboarding Step: {store.onboarding_step}")
        else:
            print("❌ Store not found!")
            return None
        
        # Query current subscription
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        if subscription:
            print_subsection("Current Subscription")
            print(f"   Subscription ID: {subscription.id}")
            print(f"   Plan ID: {subscription.plan_id}")
            print(f"   Status: {subscription.status}")
            print(f"   Shopify Subscription ID: {subscription.shopify_subscription_id}")
            print(f"   Shopify Recurring Charge ID: {subscription.shopify_recurring_charge_id}")
            print(f"   Current Period Start: {subscription.current_period_start}")
            print(f"   Current Period End: {subscription.current_period_end}")
            print(f"   Created At: {subscription.created_at}")
            
            # Get plan details
            plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
            if plan:
                print(f"   Plan Name: {plan.name}")
                print(f"   Plan Slug: {plan.slug}")
                print(f"   Plan Price: ${plan.price_monthly}")
        else:
            print_subsection("Current Subscription")
            print("   No subscription found for this store")
            subscription = None
        
        # Query all plans
        plans = session.query(Plan).all()
        print_subsection("Available Plans")
        for plan in plans:
            print(f"   - {plan.name} (slug: {plan.slug}): ${plan.price_monthly}/month, {plan.revenue_share_percentage}% revenue share")
        
        return subscription


async def step_2_remove_subscription(subscription):
    """Step 2: Remove current subscription if exists."""
    print_section("STEP 2: Remove Current Subscription")
    
    if not subscription:
        print("   No existing subscription to remove")
        return True
    
    with Session(engine) as session:
        # Get the subscription again (fresh session)
        sub = session.query(Subscription).filter(
            Subscription.id == subscription.id
        ).first()
        
        if sub:
            print(f"   Removing subscription: {sub.id}")
            print(f"   Current status: {sub.status}")
            
            # If there's a Shopify subscription, try to cancel it
            if sub.shopify_subscription_id or sub.shopify_recurring_charge_id:
                sub_id = sub.shopify_subscription_id or sub.shopify_recurring_charge_id
                print(f"   Cancelling Shopify subscription: {sub_id}")
                try:
                    result = await ShopifyBillingService.cancel_app_subscription(TEST_STORE_ID)
                    print(f"   Shopify cancellation result: {result}")
                except Exception as e:
                    print(f"   ⚠️  Failed to cancel Shopify subscription: {e}")
                    print("   Continuing with local deletion...")
            
            # Delete the subscription
            session.delete(sub)
            session.commit()
            print("   ✅ Subscription removed successfully")
        else:
            print("   Subscription already removed")
    
    return True


async def step_3_create_growth_subscription():
    """Step 3: Create new Growth plan subscription."""
    print_section("STEP 3: Create Growth Plan Subscription")
    
    with Session(engine) as session:
        # Get Growth plan
        growth_plan = session.query(Plan).filter(Plan.slug == "growth").first()
        if not growth_plan:
            print("❌ Growth plan not found!")
            return None
        
        print(f"   Growth Plan ID: {growth_plan.id}")
        print(f"   Growth Plan Name: {growth_plan.name}")
        print(f"   Growth Plan Price: ${growth_plan.price_monthly}/month")
        print(f"   Revenue Share: {growth_plan.revenue_share_percentage}%")
    
    # Create subscription
    print("\n   Creating subscription...")
    try:
        subscription, shopify_billing = await BillingService.create_subscription(
            store_id=TEST_STORE_ID,
            plan_id=growth_plan.id
        )
        
        print(f"\n   ✅ Subscription created successfully!")
        print(f"   Subscription ID: {subscription.id}")
        print(f"   Status: {subscription.status}")
        print(f"   Plan ID: {subscription.plan_id}")
        print(f"   Current Period Start: {subscription.current_period_start}")
        print(f"   Current Period End: {subscription.current_period_end}")
        
        if shopify_billing:
            print(f"\n   Shopify Billing Info:")
            print(f"   - Subscription ID: {shopify_billing.get('subscription_id')}")
            print(f"   - Charge ID: {shopify_billing.get('charge_id')}")
            print(f"   - Requires Confirmation: {shopify_billing.get('requires_confirmation')}")
            print(f"   - Confirmation URL: {shopify_billing.get('confirmation_url')}")
        else:
            print("\n   ⚠️  No Shopify billing info returned")
        
        return subscription, shopify_billing
        
    except Exception as e:
        print(f"\n   ❌ Failed to create subscription: {e}")
        import traceback
        traceback.print_exc()
        return None, None


async def step_4_verify_shopify_subscription(subscription):
    """Step 4: Verify AppSubscription in Shopify."""
    print_section("STEP 4: Verify AppSubscription in Shopify")
    
    if not subscription:
        print("   No subscription to verify")
        return None
    
    try:
        print("   Querying Shopify for subscription details...")
        result = await ShopifyBillingService.get_app_subscription(TEST_STORE_ID)
        
        if result.get("success"):
            print("\n   ✅ Shopify AppSubscription found!")
            print(f"   Subscription ID: {result.get('subscription_id')}")
            print(f"   Name: {result.get('name')}")
            print(f"   Status: {result.get('status')}")
            print(f"   Price: ${result.get('price')}")
            print(f"   Capped Amount: ${result.get('capped_amount')}")
            print(f"   Balance Used: ${result.get('balance_used')}")
            print(f"   Balance Remaining: ${result.get('balance_remaining')}")
            print(f"   Test Mode: {result.get('test')}")
            print(f"   Current Period End: {result.get('current_period_end')}")
        else:
            print(f"\n   ⚠️  Shopify AppSubscription not found or error:")
            print(f"   Error: {result.get('error')}")
        
        return result
        
    except Exception as e:
        print(f"\n   ❌ Failed to verify Shopify subscription: {e}")
        import traceback
        traceback.print_exc()
        return None


async def step_5_verify_tables():
    """Step 5: Query and verify all affected tables."""
    print_section("STEP 5: Verify Database Tables")
    
    with Session(engine) as session:
        # Query subscriptions table
        subscriptions = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).all()
        
        print_table_result(
            "subscriptions",
            [{
                "id": str(s.id),
                "plan_id": str(s.plan_id),
                "status": s.status,
                "shopify_subscription_id": s.shopify_subscription_id,
                "shopify_recurring_charge_id": s.shopify_recurring_charge_id,
                "current_period_start": s.current_period_start,
                "current_period_end": s.current_period_end
            } for s in subscriptions],
            expected_count=1
        )
        
        # Query plans table
        plans = session.query(Plan).all()
        print_table_result(
            "plans",
            [{
                "id": str(p.id),
                "name": p.name,
                "slug": p.slug,
                "price_monthly": float(p.price_monthly),
                "revenue_share_percentage": float(p.revenue_share_percentage)
            } for p in plans]
        )
        
        # Query store info
        store = session.query(Store).filter(Store.id == TEST_STORE_ID).first()
        if store:
            print_table_result(
                "stores",
                [{
                    "id": str(store.id),
                    "domain": store.domain,
                    "name": store.name,
                    "onboarding_complete": store.onboarding_complete,
                    "onboarding_step": store.onboarding_step
                }]
            )


def print_flow_summary():
    """Print the overall flow summary."""
    print_section("BILLING FLOW SUMMARY")
    
    print("""
📋 OVERALL FLOW:

1. QUERY CURRENT STATE
   ├── Table: stores
   │   └── Get store info (domain, name, onboarding status)
   ├── Table: subscriptions
   │   └── Get current subscription (if exists)
   └── Table: plans
       └── List available plans

2. REMOVE EXISTING SUBSCRIPTION (if exists)
   ├── Call Shopify: appSubscriptionCancel (if Shopify ID exists)
   └── Table: subscriptions
       └── DELETE record

3. CREATE GROWTH PLAN SUBSCRIPTION
   ├── Table: plans
   │   └── SELECT growth plan
   ├── Call Shopify: appSubscriptionCreate
   │   ├── Creates AppSubscription with:
   │   │   ├── AppRecurringPricingDetails: $29/month
   │   │   └── AppUsagePricingDetails: cappedAmount $500
   │   └── Returns confirmationUrl
   └── Table: subscriptions
       └── INSERT new record with:
           ├── store_id
           ├── plan_id (growth)
           ├── status = "pending"
           ├── shopify_subscription_id
           ├── shopify_recurring_charge_id
           ├── current_period_start
           └── current_period_end

4. VERIFY SHOPIFY SUBSCRIPTION
   ├── Call Shopify: GetAppSubscription query
   └── Verify:
       ├── Subscription exists
       ├── Status is correct
       ├── Pricing matches plan
       └── Usage pricing configured

5. VERIFY DATABASE TABLES
   ├── Table: subscriptions
   │   └── Expect: 1 record with growth plan
   ├── Table: plans
   │   └── Expect: All plans available
   └── Table: stores
       └── Expect: Store exists with correct info

📊 EXPECTED RESULTS:

✅ subscriptions table:
   - 1 record for store c0bd2655-f86e-4441-bf59-a7080e72f3e5
   - plan_id = Growth plan ID
   - status = "pending" (until merchant confirms)
   - shopify_subscription_id = Valid Shopify AppSubscription ID
   - shopify_recurring_charge_id = Same as subscription_id (backward compat)
   - current_period_start = Today
   - current_period_end = Today + 30 days

✅ Shopify AppSubscription:
   - Name: "Yona Marketing - Growth"
   - Status: "PENDING" (awaiting merchant confirmation)
   - Line Items:
     1. Recurring: $29/month
     2. Usage: cappedAmount $500
   - Confirmation URL: Valid Shopify URL
""")


async def main():
    """Main test execution."""
    print("=" * 80)
    print(" BILLING FLOW TEST")
    print(f" Store ID: {TEST_STORE_ID}")
    print(f" Started at: {datetime.now()}")
    print("=" * 80)
    
    # Print flow summary first
    print_flow_summary()
    
    # Execute steps
    subscription = await step_1_query_current_state()
    
    await step_2_remove_subscription(subscription)
    
    new_subscription, shopify_billing = await step_3_create_growth_subscription()
    
    if new_subscription:
        await step_4_verify_shopify_subscription(new_subscription)
    
    await step_5_verify_tables()
    
    print_section("TEST COMPLETED")
    print(f"Finished at: {datetime.now()}")
    
    # If there's a confirmation URL, print it prominently
    if shopify_billing and shopify_billing.get("confirmation_url"):
        print("\n" + "🎯 " * 20)
        print("\n⚠️  ACTION REQUIRED:")
        print("   The merchant needs to confirm the subscription in Shopify.")
        print("\n   Confirmation URL:")
        print(f"   {shopify_billing.get('confirmation_url')}")
        print("\n" + "🎯 " * 20)


if __name__ == "__main__":
    asyncio.run(main())
