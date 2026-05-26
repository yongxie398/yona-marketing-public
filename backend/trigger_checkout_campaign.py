"""
Trigger Checkout Abandoned Campaign Manually

This script uses the scheduler API to manually trigger a cart_abandonment campaign,
bypassing all blocking checks (fatigue, business rules, control group, etc.)
"""

import asyncio
import sys
import os
from uuid import UUID
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

# Configuration
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


async def get_customer_info(customer_id: str, store_id: str):
    """Get customer information"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, email, first_name, last_name, email_opt_in
                FROM customers
                WHERE id = :customer_id
                AND store_id = :store_id
            """),
            {"customer_id": customer_id, "store_id": store_id}
        )
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "email": row[1],
                "first_name": row[2],
                "last_name": row[3],
                "email_opt_in": row[4]
            }
        return None


async def schedule_campaign_manually():
    """Manually schedule a cart_abandonment campaign"""
    from app.services.campaign_scheduler import campaign_scheduler
    
    print("=" * 80)
    print("MANUALLY TRIGGERING CHECKOUT ABANDONED CAMPAIGN")
    print("=" * 80)
    
    # Get customer info
    customer = await get_customer_info(CUSTOMER_ID, STORE_ID)
    if not customer:
        print(f"❌ Customer not found: {CUSTOMER_ID}")
        return
    
    print(f"\nCustomer Info:")
    print(f"   ID: {customer['id']}")
    print(f"   Email: {customer['email']}")
    print(f"   Name: {customer['first_name']} {customer['last_name']}")
    print(f"   Email Opt-in: {customer['email_opt_in']}")
    
    # Schedule the campaign
    print(f"\n📅 Scheduling cart_abandonment campaign...")
    
    context = {
        "manual": True,
        "scheduled_at": datetime.now(timezone.utc).isoformat(),
        "customer": customer,
        "bypass_checks": True
    }
    
    try:
        decision_id = await campaign_scheduler.schedule_campaign(
            store_id=STORE_ID,
            customer_id=CUSTOMER_ID,
            campaign_type="cart_abandonment",
            context=context,
            custom_delay_minutes=0  # Send immediately
        )
        
        if decision_id:
            print(f"✅ Campaign scheduled successfully!")
            print(f"   Decision ID: {decision_id}")
            print(f"   Campaign Type: cart_abandonment")
            print(f"   Store ID: {STORE_ID}")
            print(f"   Customer ID: {CUSTOMER_ID}")
            print(f"\n📧 The email should be sent shortly.")
            
            # Check the campaign_execution table
            await check_campaign_status(decision_id)
        else:
            print(f"❌ Failed to schedule campaign - no decision_id returned")
            
    except Exception as e:
        print(f"❌ Error scheduling campaign: {e}")
        import traceback
        traceback.print_exc()


async def check_campaign_status(decision_id: str):
    """Check the status of the scheduled campaign"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, status, scheduled_at, executed_at, error_message
                FROM campaign_execution
                WHERE decision_id = :decision_id
            """),
            {"decision_id": decision_id}
        )
        row = result.fetchone()
        if row:
            print(f"\n📊 Campaign Execution Status:")
            print(f"   Execution ID: {row[0]}")
            print(f"   Status: {row[1]}")
            print(f"   Scheduled At: {row[2]}")
            print(f"   Executed At: {row[3]}")
            if row[4]:
                print(f"   Error: {row[4]}")
        else:
            print(f"\n⚠️  No campaign_execution record found yet")


async def check_recent_messages():
    """Check recent messages for this customer"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, subject, status, sent_at, created_at
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        messages = result.fetchall()
        if messages:
            print(f"\n📧 Recent Messages:")
            for msg in messages:
                print(f"   - {msg[1]} ({msg[2]}) - {msg[4]}")
        else:
            print(f"\n📧 No messages found for this customer")


async def main():
    """Main function"""
    await schedule_campaign_manually()
    await check_recent_messages()
    
    print("\n" + "=" * 80)
    print("NEXT STEPS")
    print("=" * 80)
    print("""
1. Check if the email was sent by looking at the messages table
2. Check the campaign_execution table for execution status
3. Check your email provider (Resend/SES) for delivery logs
4. If the email is not sent within 1 minute, check the scheduler logs

To check the scheduler status:
   GET /api/v1/scheduler/scheduled

To trigger the scheduler manually:
   POST /api/v1/scheduler/trigger
""")


if __name__ == "__main__":
    asyncio.run(main())
