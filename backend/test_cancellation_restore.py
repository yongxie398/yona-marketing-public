"""
Restore subscription state for testing.
"""
import asyncio
import sys
import os
from uuid import UUID
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from sqlalchemy.orm import Session
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store


async def restore_subscription():
    """Restore the subscription to active state for testing."""
    store_id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    
    print("=" * 80)
    print("RESTORE: Resetting subscription to active state")
    print("=" * 80)
    
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id
        ).first()
        
        print(f"\nBefore restore:")
        print(f"  Store paused: {store.paused if store else 'N/A'}")
        print(f"  Subscription status: {subscription.status if subscription else 'N/A'}")
        print(f"  Subscription cancelled_at: {subscription.cancelled_at if subscription else 'N/A'}")
        
        if store:
            store.paused = False
            print(f"\n  -> Reset store.paused = False")
            
        if subscription:
            subscription.status = "active"
            subscription.cancelled_at = None
            subscription.pending_cancellation = False
            subscription.shopify_status = "ACTIVE"
            print(f"  -> Reset subscription.status = 'active'")
            print(f"  -> Reset subscription.cancelled_at = None")
        
        session.commit()
        print("\n  Changes committed to database")
        
        # Verify
        session.refresh(store)
        session.refresh(subscription)
        print(f"\nAfter restore:")
        print(f"  Store paused: {store.paused}")
        print(f"  Subscription status: {subscription.status}")
        print(f"  Subscription cancelled_at: {subscription.cancelled_at}")
        
    print("\n" + "=" * 80)
    print("⚠️  WARNING: Database state restored, but Shopify subscription is still cancelled!")
    print("=" * 80)
    print("\nYou need to reactivate the subscription in Shopify.")
    print("Options:")
    print("  1. Use Shopify Partner Dashboard > Apps > Yona Marketing > Subscriptions")
    print("  2. Or create a new subscription via the app billing flow")


if __name__ == "__main__":
    asyncio.run(restore_subscription())
