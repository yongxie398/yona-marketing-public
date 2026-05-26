"""
Script to check and fix missing store_billing_summaries entry for a store.
This is a temporary fix for stores that were reinstalled without billing summary initialization.
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta
from uuid import UUID

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.cost_control_service import CostControlService
from app.services.multitenancy_service import StoreService


async def check_store_billing_summary(store_domain: str):
    """Check if a store has a billing summary entry for the current month."""
    print(f"\n=== Checking billing summary for store: {store_domain} ===\n")
    
    with Session(engine) as session:
        # Get store by domain
        result = session.execute(
            text("""
                SELECT id, domain, status, installed_at, created_at
                FROM stores
                WHERE domain = :domain
            """),
            {"domain": store_domain}
        )
        store = result.fetchone()
        
        if not store:
            print(f"❌ Store not found: {store_domain}")
            return None
        
        store_id = store[0]
        print(f"✅ Store found:")
        print(f"   ID: {store_id}")
        print(f"   Domain: {store[1]}")
        print(f"   Status: {store[2]}")
        print(f"   Installed at: {store[3]}")
        print(f"   Created at: {store[4]}")
        
        # Check for billing summary entries
        result = session.execute(
            text("""
                SELECT id, billing_period_start, billing_period_end, 
                       total_recovered_revenue, free_tier_remaining, 
                       billable_revenue, calculated_fee, ai_messages_sent,
                       ai_cost_incurred, emails_sent, status, created_at
                FROM store_billing_summaries
                WHERE store_id = :store_id
                ORDER BY billing_period_start DESC
            """),
            {"store_id": store_id}
        )
        summaries = result.fetchall()
        
        if not summaries:
            print(f"\n❌ No billing summaries found for this store!")
            return store_id
        
        print(f"\n✅ Found {len(summaries)} billing summary record(s):")
        for summary in summaries:
            print(f"\n   Summary ID: {summary[0]}")
            print(f"   Period: {summary[1]} to {summary[2]}")
            print(f"   Total Recovered Revenue: ${summary[3]}")
            print(f"   Free Tier Remaining: ${summary[4]}")
            print(f"   Billable Revenue: ${summary[5]}")
            print(f"   Calculated Fee: ${summary[6]}")
            print(f"   AI Messages Sent: {summary[7]}")
            print(f"   AI Cost Incurred: ${summary[8]}")
            print(f"   Emails Sent: {summary[9]}")
            print(f"   Status: {summary[10]}")
            print(f"   Created at: {summary[11]}")
        
        return store_id


async def fix_billing_summary(store_domain: str):
    """Initialize billing summary for a store if missing."""
    store_id = await check_store_billing_summary(store_domain)
    
    if not store_id:
        print(f"\n❌ Cannot fix billing summary - store not found: {store_domain}")
        return False
    
    print(f"\n=== Attempting to fix billing summary for store: {store_domain} ===\n")
    
    # Initialize billing summary using the CostControlService
    result = await CostControlService.initialize_store_billing_summary(store_id)
    
    if result.get("success"):
        if result.get("created"):
            print(f"✅ Billing summary created successfully!")
            print(f"   Summary ID: {result.get('summary_id')}")
            print(f"   Free Tier Remaining: ${result.get('free_tier_remaining', 'N/A')}")
        else:
            print(f"ℹ️ Billing summary already exists for current period.")
            print(f"   Summary ID: {result.get('summary_id')}")
        return True
    else:
        print(f"❌ Failed to create billing summary:")
        print(f"   Error: {result.get('error')}")
        return False


async def main():
    """Main function to check and fix billing summary for yona-prod.myshopify.com."""
    store_domain = "yona-prod.myshopify.com"
    
    print("=" * 70)
    print("Store Billing Summary Check and Fix Tool")
    print("=" * 70)
    
    # First check the current state
    store_id = await check_store_billing_summary(store_domain)
    
    if store_id:
        # Check if we need to create a billing summary
        with Session(engine) as session:
            start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            result = session.execute(
                text("""
                    SELECT id FROM store_billing_summaries
                    WHERE store_id = :store_id
                    AND billing_period_start = :start_of_month
                """),
                {"store_id": store_id, "start_of_month": start_of_month}
            )
            existing = result.fetchone()
            
            if not existing:
                print(f"\n⚠️  No billing summary found for current month. Creating one now...")
                await fix_billing_summary(store_domain)
            else:
                print(f"\n✅ Billing summary already exists for current month. No action needed.")
    
    print("\n" + "=" * 70)
    print("Done!")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
