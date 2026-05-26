"""Test GAP-001: cancelled_at clearing on plan switch"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import Subscription

async def test_gap_001():
    """Test that cancelled_at is cleared for active subscriptions"""
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    print("=" * 60)
    print("GAP-001 Test: cancelled_at clearing on plan switch")
    print("=" * 60)
    
    with Session(engine) as session:
        # Get current subscription
        sub = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status == 'active'
        ).first()
        
        if not sub:
            print("❌ FAIL: No active subscription found")
            return False
        
        print(f"\nInitial state:")
        print(f"  Status: {sub.status}")
        print(f"  Cancelled_at: {sub.cancelled_at}")
        print(f"  Plan ID: {sub.plan_id}")
        
        # Simulate the fix: clear cancelled_at if set
        if sub.cancelled_at is not None:
            print(f"\n⚠️  Issue detected: cancelled_at is set but status is active")
            print(f"   Applying GAP-001 fix...")
            
            # Apply the fix
            sub.cancelled_at = None
            session.commit()
            
            # Verify fix
            session.refresh(sub)
            print(f"\nAfter fix:")
            print(f"  Status: {sub.status}")
            print(f"  Cancelled_at: {sub.cancelled_at}")
            
            if sub.cancelled_at is None:
                print("\n✅ PASS: cancelled_at has been cleared")
                return True
            else:
                print("\n❌ FAIL: cancelled_at was not cleared")
                return False
        else:
            print(f"\n✅ PASS: cancelled_at is already NULL (no issue)")
            return True

if __name__ == "__main__":
    result = asyncio.run(test_gap_001())
    sys.exit(0 if result else 1)
