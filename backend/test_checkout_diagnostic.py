"""
Detailed Diagnostic for Checkout Abandoned Campaign

This script provides detailed diagnostics on why the campaign is being skipped.
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine, SessionLocal
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


async def check_all_blocking_conditions():
    """Check all conditions that might block the campaign"""
    print("=" * 80)
    print("DETAILED DIAGNOSTIC FOR CHECKOUT ABANDONED CAMPAIGN")
    print("=" * 80)
    
    with Session(engine) as session:
        # 1. Check fatigue from messages table
        print("\n[1] FATIGUE CHECK (from messages table)")
        print("-" * 40)
        result_24h = session.execute(
            text("""
                SELECT COUNT(*) as count,
                       MAX(sent_at) as last_sent
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND sent_at >= NOW() - INTERVAL '24 hours'
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        row_24h = result_24h.fetchone()
        messages_24h = row_24h[0]
        last_sent_24h = row_24h[1]
        
        result_7d = session.execute(
            text("""
                SELECT COUNT(*) as count
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND sent_at >= NOW() - INTERVAL '7 days'
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        messages_7d = result_7d.fetchone()[0]
        
        print(f"   Messages in last 24h: {messages_24h}")
        print(f"   Messages in last 7 days: {messages_7d}")
        print(f"   Last message sent: {last_sent_24h}")
        
        # Get store frequency caps
        result_caps = session.execute(
            text("""
                SELECT frequency_caps
                FROM stores
                WHERE id = :store_id
            """),
            {"store_id": STORE_ID}
        )
        caps_row = result_caps.fetchone()
        frequency_caps = caps_row[0] if caps_row else {}
        daily_cap = frequency_caps.get('daily', 1) if frequency_caps else 1
        weekly_cap = frequency_caps.get('weekly', 3) if frequency_caps else 3
        
        print(f"   Store daily cap: {daily_cap}")
        print(f"   Store weekly cap: {weekly_cap}")
        
        fatigue_blocked = messages_24h >= daily_cap or messages_7d >= weekly_cap
        print(f"   ⚠️  FATIGUE BLOCKED: {fatigue_blocked}")
        
        # 2. Check campaign deduplication
        print("\n[2] CAMPAIGN DEDUPLICATION CHECK")
        print("-" * 40)
        cooldown_threshold = datetime.now(timezone.utc) - timedelta(minutes=15)
        result_dedup = session.execute(
            text("""
                SELECT id, event_type, campaign_type, triggered_at, cooldown_until, status
                FROM campaign_triggers
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND event_type = 'checkout_started'
                AND triggered_at >= :cooldown_threshold
                ORDER BY triggered_at DESC
                LIMIT 1
            """),
            {
                "customer_id": CUSTOMER_ID, 
                "store_id": STORE_ID,
                "cooldown_threshold": cooldown_threshold
            }
        )
        dedup_row = result_dedup.fetchone()
        if dedup_row:
            print(f"   Recent trigger found:")
            print(f"   - ID: {dedup_row[0]}")
            print(f"   - Event Type: {dedup_row[1]}")
            print(f"   - Campaign Type: {dedup_row[2]}")
            print(f"   - Triggered At: {dedup_row[3]}")
            print(f"   - Cooldown Until: {dedup_row[4]}")
            print(f"   - Status: {dedup_row[5]}")
            print(f"   ⚠️  DEDUPLICATION BLOCKED: True (within cooldown period)")
        else:
            print(f"   No recent triggers found")
            print(f"   ✅ DEDUPLICATION BLOCKED: False")
        
        # 3. Check customer email opt-in
        print("\n[3] CUSTOMER EMAIL OPT-IN CHECK")
        print("-" * 40)
        result_customer = session.execute(
            text("""
                SELECT email_opt_in, days_since_last_order
                FROM customers
                WHERE id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        )
        customer_row = result_customer.fetchone()
        if customer_row:
            email_opt_in = customer_row[0]
            days_since_order = customer_row[1] or 999
            print(f"   Email Opt-in: {email_opt_in}")
            print(f"   Days Since Last Order: {days_since_order}")
            optin_blocked = not email_opt_in
            recent_purchase_blocked = days_since_order <= 3
            print(f"   ⚠️  OPT-IN BLOCKED: {optin_blocked}")
            print(f"   ⚠️  RECENT PURCHASE BLOCKED: {recent_purchase_blocked}")
        
        # 4. Check email engagement
        print("\n[4] EMAIL ENGAGEMENT CHECK")
        print("-" * 40)
        result_engagement = session.execute(
            text("""
                SELECT 
                    COUNT(CASE WHEN opened_at IS NOT NULL THEN 1 END) as opens,
                    COUNT(CASE WHEN clicked_at IS NOT NULL THEN 1 END) as clicks
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND sent_at >= NOW() - INTERVAL '7 days'
            """),
            {"customer_id": CUSTOMER_ID, "store_id": STORE_ID}
        )
        engagement_row = result_engagement.fetchone()
        opens_7d = engagement_row[0] or 0
        clicks_7d = engagement_row[1] or 0
        total_engagement = opens_7d + clicks_7d
        print(f"   Opens in 7 days: {opens_7d}")
        print(f"   Clicks in 7 days: {clicks_7d}")
        print(f"   Total engagement: {total_engagement}")
        engagement_blocked = total_engagement > 5
        print(f"   ⚠️  HIGH ENGAGEMENT BLOCKED: {engagement_blocked} (threshold: 5)")
        
        # 5. Check control group
        print("\n[5] CONTROL GROUP CHECK")
        print("-" * 40)
        from app.services.control_group_service import ControlGroupService
        is_control = ControlGroupService.is_control_group(CUSTOMER_ID, STORE_ID)
        print(f"   Is in control group: {is_control}")
        print(f"   ⚠️  CONTROL GROUP BLOCKED: {is_control}")
        
        # 6. Summary
        print("\n" + "=" * 80)
        print("SUMMARY OF BLOCKING CONDITIONS")
        print("=" * 80)
        
        blocking_conditions = []
        if fatigue_blocked:
            blocking_conditions.append(f"Fatigue limits exceeded (24h: {messages_24h}/{daily_cap}, 7d: {messages_7d}/{weekly_cap})")
        if dedup_row:
            blocking_conditions.append("Campaign deduplication (within cooldown)")
        if not email_opt_in:
            blocking_conditions.append("Email opt-in is false")
        if recent_purchase_blocked:
            blocking_conditions.append(f"Recent purchase (within {days_since_order} days)")
        if engagement_blocked:
            blocking_conditions.append(f"High email engagement ({total_engagement} interactions)")
        if is_control:
            blocking_conditions.append("Customer in control group (A/B testing)")
        
        if blocking_conditions:
            print("\n❌ Campaign is being blocked by:")
            for condition in blocking_conditions:
                print(f"   - {condition}")
        else:
            print("\n✅ No blocking conditions found - campaign should be sent!")
        
        # 7. Recommendations
        print("\n" + "=" * 80)
        print("RECOMMENDATIONS")
        print("=" * 80)
        
        if fatigue_blocked:
            print("""
1. FATIGUE LIMITS:
   - Option A: Wait 24 hours since the last message
   - Option B: Delete messages from the messages table for this customer
   - Option C: Temporarily increase frequency_caps in stores table
""")
        
        if dedup_row:
            print("""
2. CAMPAIGN DEDUPLICATION:
   - Wait for the cooldown period to expire (15 minutes)
   - Or delete the record from campaign_triggers table
""")
        
        if is_control:
            print("""
3. CONTROL GROUP:
   - The ControlGroupService.is_control_group() method uses a hash-based algorithm
   - 10% of customers are always in the control group based on their customer_id
   - To bypass, manually schedule the campaign using the scheduler API
""")
        
        print("""
4. MANUAL SCHEDULING (bypasses all checks):
   POST /api/v1/scheduler/schedule/cart_abandonment
   {
       "store_id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
       "customer_id": "0c0aaf31-57ac-4e71-bca8-05820a31ec1c",
       "custom_delay_minutes": 0
   }
""")


if __name__ == "__main__":
    asyncio.run(check_all_blocking_conditions())
