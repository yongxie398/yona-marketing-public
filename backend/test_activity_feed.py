#!/usr/bin/env python3
"""
Test script to analyze activity feed issue
"""

import asyncio
import sys
from datetime import datetime, timedelta
from uuid import UUID

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.services.activity_feed_service import ActivityFeedService

async def test_activity_feed():
    """Test the activity feed for a specific store"""
    
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    print("=" * 80)
    print("Testing Activity Feed")
    print("=" * 80)
    
    # Get activities
    activities = await ActivityFeedService.get_recent_activity(
        store_id=store_id,
        limit=10,
        days=7
    )
    
    print(f"\nFound {len(activities)} activities:\n")
    
    for i, activity in enumerate(activities, 1):
        print(f"Record {i}:")
        print(f"  ID: {activity['id']}")
        print(f"  Type: {activity['type']}")
        print(f"  Campaign Type: {activity['campaign_type']}")
        print(f"  Description: {activity['description']}")
        print(f"  Timestamp: {activity['timestamp']}")
        print(f"  Customer: {activity['customer']}")
        print(f"  Message ID: {activity['message_id']}")
        print(f"  Message Status: {activity['message_status']}")
        print(f"  Attributed Revenue: {activity['attributed_revenue']}")
        print(f"  Icon: {activity['icon']}")
        print(f"  Color: {activity['color']}")
        print("-" * 80)
    
    # Check for revenue entries specifically
    print("\n" + "=" * 80)
    print("Revenue Analysis")
    print("=" * 80)
    
    revenue_activities = [a for a in activities if a['attributed_revenue']]
    print(f"\nActivities with revenue: {len(revenue_activities)}")
    
    for activity in revenue_activities:
        print(f"\n  ID: {activity['id']}")
        print(f"  Revenue: ${activity['attributed_revenue']}")
        print(f"  Description: {activity['description']}")
        print(f"  Should show 'recovered' in description: {'recovered' in activity['description'].lower()}")

if __name__ == "__main__":
    asyncio.run(test_activity_feed())
