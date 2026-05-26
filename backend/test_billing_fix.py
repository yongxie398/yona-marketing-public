"""
Test script for billing fix verification
Uses local development database directly (no mocking)
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import UUID

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store
from app.services.subscription_sync_service import SubscriptionSyncService
from app.services.cancellation_service import CancellationService
from sqlalchemy.orm import Session


# Test configuration
TEST_STORE_ID = "f316a27e-bab5-4cf2-b622-965d384c368f"
TEST_SUBSCRIPTION_ID = "81317fa8-8e57-4a45-a194-843d3fe1f7c0"
TEST_SHOPIFY_SUB_ID = "test-shopify-sub-81317fa8"
TEST_SHOP_DOMAIN = "test-cancel-store-create-cancel.myshopify.com"


def print_separator(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def get_subscription_status(session, store_id):
    """Get current subscription status"""
    subscription = session.query(Subscription).filter(
        Subscription.store_id == store_id
    ).first()
    
    if not subscription:
        return None
    
    return {
        "id": str(subscription.id),
        "store_id": str(subscription.store_id),
        "status": subscription.status,
        "pause_start": subscription.pause_start,
        "pause_end": subscription.pause_end,
        "shopify_subscription_id": subscription.shopify_subscription_id,
        "current_period_start": subscription.current_period_start,
        "current_period_end": subscription.current_period_end,
    }


def print_subscription_status(status):
    """Pretty print subscription status"""
    if not status:
        print("  No subscription found")
        return
    
    print(f"  ID: {status['id']}")
    print(f"  Store ID: {status['store_id']}")
    print(f"  Status: {status['status']}")
    print(f"  Pause Start: {status['pause_start']}")
    print(f"  Pause End: {status['pause_end']}")
    print(f"  Shopify Sub ID: {status['shopify_subscription_id']}")
    print(f"  Period Start: {status['current_period_start']}")
    print(f"  Period End: {status['current_period_end']}")


async def test_1_pause_subscription_flow():
    """Test 1: Pause Subscription Flow"""
    print_separator("TEST 1: Pause Subscription Flow")
    
    with Session(engine) as session:
        # Step 1: Record initial state
        print("\n1. Initial state:")
        initial_status = get_subscription_status(session, TEST_STORE_ID)
        print_subscription_status(initial_status)
        
        # Reset to active if needed
        if initial_status['status'] != 'active':
            print(f"\n  Resetting subscription to active...")
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID
            ).first()
            subscription.status = 'active'
            subscription.pause_start = None
            subscription.pause_end = None
            session.commit()
            
            initial_status = get_subscription_status(session, TEST_STORE_ID)
            print("\n  After reset:")
            print_subscription_status(initial_status)
        
        # Step 2: Manually set to "pausing" state (simulating the pause operation)
        print("\n2. Setting status to 'pausing'...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'pausing'
        subscription.pause_start = datetime.now(timezone.utc)
        subscription.pause_end = datetime.now(timezone.utc) + timedelta(days=7)
        session.commit()
        
        pausing_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  After setting 'pausing':")
        print_subscription_status(pausing_status)
        
        # Verify pausing state
        assert pausing_status['status'] == 'pausing', f"Expected status='pausing', got '{pausing_status['status']}'"
        assert pausing_status['pause_start'] is not None, "pause_start should be set"
        assert pausing_status['pause_end'] is not None, "pause_end should be set"
        print("\n  ✓ Status is 'pausing' with pause dates set")
        
        # Step 3: Simulate webhook receiving "cancelled" status
        print("\n3. Simulating webhook with 'cancelled' status...")
        
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "cancelled",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),  # Include updated_at for idempotency test
            "current_period_start": None,
            "current_period_end": None
        }
        
        # Call sync service
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="webhook"
        )
        session.commit()
        
        final_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  After webhook processing:")
        print_subscription_status(final_status)
        
        # Verify final state
        assert final_status['status'] == 'paused', f"Expected status='paused', got '{final_status['status']}'"
        assert final_status['pause_start'] is not None, "pause_start should still be set"
        assert final_status['pause_end'] is not None, "pause_end should still be set"
        print("\n  ✓ Status converted to 'paused', pause dates preserved")
        
        print("\n✅ TEST 1 PASSED: Pause flow works correctly")
        return True


async def test_2_resume_subscription_flow():
    """Test 2: Resume Subscription Flow"""
    print_separator("TEST 2: Resume Subscription Flow")
    
    with Session(engine) as session:
        # Step 1: Ensure subscription is paused
        print("\n1. Setting up paused subscription...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'paused'
        subscription.pause_start = datetime.now(timezone.utc) - timedelta(days=7)
        subscription.pause_end = datetime.now(timezone.utc)
        session.commit()
        
        paused_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Paused state:")
        print_subscription_status(paused_status)
        
        assert paused_status['status'] == 'paused', f"Expected status='paused', got '{paused_status['status']}'"
        assert paused_status['pause_start'] is not None, "pause_start should be set"
        assert paused_status['pause_end'] is not None, "pause_end should be set"
        
        # Step 2: Simulate callback/webhook with "active" status
        print("\n2. Simulating resume with 'active' status...")
        
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "active",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),  # Include updated_at for idempotency test
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "current_period_end": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="callback"
        )
        session.commit()
        
        final_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  After resume:")
        print_subscription_status(final_status)
        
        # Verify final state
        assert final_status['status'] == 'active', f"Expected status='active', got '{final_status['status']}'"
        assert final_status['pause_start'] is None, "pause_start should be NULL after resume"
        assert final_status['pause_end'] is None, "pause_end should be NULL after resume"
        assert final_status['current_period_start'] is not None, "current_period_start should be set"
        assert final_status['current_period_end'] is not None, "current_period_end should be set"
        print("\n  ✓ Status is 'active', pause columns cleared, period dates updated")
        
        print("\n✅ TEST 2 PASSED: Resume flow clears pause columns correctly")
        return True


async def test_3_webhook_idempotency():
    """Test 3: Webhook Idempotency"""
    print_separator("TEST 3: Webhook Idempotency")
    
    with Session(engine) as session:
        # Step 1: Set subscription to paused first
        print("\n1. Setting subscription to 'paused'...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'paused'
        subscription.pause_start = datetime.now(timezone.utc) - timedelta(days=7)
        subscription.pause_end = datetime.now(timezone.utc)
        session.commit()
        
        print("\n2. Calling webhook 3 times with 'active' status...")
        
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "active",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),  # Include updated_at for idempotency test
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "current_period_end": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        }
        
        results = []
        for i in range(3):
            subscription = session.query(Subscription).filter(
                Subscription.store_id == TEST_STORE_ID
            ).first()
            
            result = await SubscriptionSyncService.sync_from_shopify(
                subscription=subscription,
                shopify_data=shopify_data,
                source="webhook"
            )
            results.append(result)
            print(f"  Call {i+1}: changes_made={result}")
            
            # Commit after first call so status changes
            if i == 0:
                session.commit()
        
        # First call should make changes (paused -> active), subsequent calls should not
        assert results[0] == True, "First call should make changes (paused -> active)"
        assert results[1] == False, "Second call should skip (no status change)"
        assert results[2] == False, "Third call should skip (no status change)"
        
        print("\n  ✓ First call made changes, subsequent calls skipped")
        print("\n✅ TEST 3 PASSED: Webhook is idempotent")
        return True


async def test_4_resume_during_pausing():
    """Test 4: Resume During 'Pausing' State"""
    print_separator("TEST 4: Resume During 'Pausing' State")
    
    with Session(engine) as session:
        # Step 1: Set subscription to "pausing"
        print("\n1. Setting subscription to 'pausing'...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'pausing'
        subscription.pause_start = datetime.now(timezone.utc)
        subscription.pause_end = datetime.now(timezone.utc) + timedelta(days=7)
        session.commit()
        
        pausing_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Pausing state:")
        print_subscription_status(pausing_status)
        
        assert pausing_status['status'] == 'pausing', f"Expected status='pausing', got '{pausing_status['status']}'"
        
        # Step 2: Simulate resume operation (convert to paused first, then resume)
        print("\n2. Converting 'pausing' to 'paused' then resuming...")
        
        # Convert to paused
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        if subscription.status == 'pausing':
            subscription.status = 'paused'
            session.commit()
            print("  Converted 'pausing' to 'paused'")
        
        # Now resume
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "active",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),  # Include updated_at for idempotency test
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "current_period_end": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="callback"
        )
        session.commit()
        
        final_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Final state:")
        print_subscription_status(final_status)
        
        # Verify
        assert final_status['status'] == 'active', f"Expected status='active', got '{final_status['status']}'"
        assert final_status['pause_start'] is None, "pause_start should be NULL"
        assert final_status['pause_end'] is None, "pause_end should be NULL"
        
        print("\n  ✓ Successfully resumed from 'pausing' state")
        print("\n✅ TEST 4 PASSED: Resume works during 'pausing' state")
        return True


async def test_5_callback_webhook_race_condition():
    """Test 5: Callback and Webhook Race Condition"""
    print_separator("TEST 5: Callback and Webhook Race Condition")
    
    with Session(engine) as session:
        # Step 1: Set subscription to paused
        print("\n1. Setting subscription to 'paused'...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'paused'
        subscription.pause_start = datetime.now(timezone.utc) - timedelta(days=7)
        subscription.pause_end = datetime.now(timezone.utc)
        subscription.updated_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        session.commit()
        
        paused_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Paused state:")
        print_subscription_status(paused_status)
        
        # Step 2: Simulate callback with timestamp T1
        print("\n2. Simulating callback with timestamp T1...")
        
        timestamp_t1 = datetime.now(timezone.utc)
        shopify_data_callback = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "active",
            "name": "Test Plan",
            "updated_at": timestamp_t1.isoformat(),
            "current_period_start": timestamp_t1.isoformat(),
            "current_period_end": (timestamp_t1 + timedelta(days=30)).isoformat()
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        result1 = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data_callback,
            source="callback"
        )
        session.commit()
        
        print(f"  Callback result: changes_made={result1}")
        assert result1 == True, "Callback should make changes"
        
        # Step 3: Simulate webhook with same timestamp T1
        print("\n3. Simulating webhook with same timestamp T1 (should be skipped)...")
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        result2 = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data_callback,  # Same timestamp
            source="webhook"
        )
        session.commit()
        
        print(f"  Webhook result: changes_made={result2}")
        assert result2 == False, "Webhook should be skipped (same timestamp)"
        
        # Step 4: Verify final state
        final_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Final state:")
        print_subscription_status(final_status)
        
        assert final_status['status'] == 'active', "Status should be active"
        
        print("\n  ✓ Race condition handled correctly")
        print("\n✅ TEST 5 PASSED: Callback and webhook race condition handled")
        return True


async def test_6_out_of_order_webhooks():
    """Test 6: Out-of-Order Webhooks"""
    print_separator("TEST 6: Out-of-Order Webhooks")
    
    with Session(engine) as session:
        # Step 1: Set subscription to active with timestamp T1
        print("\n1. Setting subscription to 'active' with timestamp T1...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        timestamp_t1 = datetime.now(timezone.utc) - timedelta(hours=1)
        subscription.status = 'active'
        subscription.pause_start = None
        subscription.pause_end = None
        subscription.updated_at = timestamp_t1
        session.commit()
        
        print(f"  Initial state: active, updated_at={timestamp_t1}")
        
        # Step 2: Send webhook with cancelled status and newer timestamp T2
        print("\n2. Sending webhook with 'cancelled' (newer timestamp T2)...")
        
        timestamp_t2 = datetime.now(timezone.utc)
        shopify_data_newer = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "cancelled",
            "name": "Test Plan",
            "updated_at": timestamp_t2.isoformat(),
            "current_period_start": None,
            "current_period_end": None
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        result1 = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data_newer,
            source="webhook"
        )
        session.commit()
        
        print(f"  Newer webhook result: changes_made={result1}")
        assert result1 == True, "Newer webhook should make changes"
        
        status_after_newer = get_subscription_status(session, TEST_STORE_ID)
        assert status_after_newer['status'] == 'cancelled', "Status should be cancelled"
        print(f"  Status after newer webhook: {status_after_newer['status']}")
        
        # Step 3: Send webhook with active status and older timestamp T1
        print("\n3. Sending webhook with 'active' (older timestamp T1, should be rejected)...")
        
        shopify_data_older = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "active",
            "name": "Test Plan",
            "updated_at": timestamp_t1.isoformat(),  # Older timestamp
            "current_period_start": timestamp_t1.isoformat(),
            "current_period_end": (timestamp_t1 + timedelta(days=30)).isoformat()
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        result2 = await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data_older,
            source="webhook"
        )
        session.commit()
        
        print(f"  Older webhook result: changes_made={result2}")
        assert result2 == False, "Older webhook should be rejected"
        
        # Step 4: Verify final state (should still be cancelled)
        final_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Final state:")
        print_subscription_status(final_status)
        
        assert final_status['status'] == 'cancelled', "Status should still be cancelled (newer data wins)"
        
        print("\n  ✓ Out-of-order webhooks handled correctly")
        print("\n✅ TEST 6 PASSED: Out-of-order webhooks handled correctly")
        return True


async def test_7_pause_vs_real_cancellation():
    """Test 7: Pause vs Real Cancellation"""
    print_separator("TEST 7: Pause vs Real Cancellation")
    
    with Session(engine) as session:
        # Part 1: Pausing state → cancelled webhook → paused
        print("\n1. Testing: Pausing → Cancelled Webhook → Paused")
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'pausing'
        subscription.pause_start = datetime.now(timezone.utc)
        subscription.pause_end = datetime.now(timezone.utc) + timedelta(days=7)
        session.commit()
        
        print("  Set status to 'pausing'")
        
        # Send cancelled webhook
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "cancelled",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "current_period_start": None,
            "current_period_end": None
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="webhook"
        )
        session.commit()
        
        status1 = get_subscription_status(session, TEST_STORE_ID)
        print(f"  After cancelled webhook: status={status1['status']}")
        assert status1['status'] == 'paused', "Pausing → cancelled webhook should become paused"
        
        # Part 2: Active state → cancelled webhook → cancelled
        print("\n2. Testing: Active → Cancelled Webhook → Cancelled")
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'active'
        subscription.pause_start = None
        subscription.pause_end = None
        session.commit()
        
        print("  Set status to 'active'")
        
        # Send cancelled webhook
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "cancelled",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "current_period_start": None,
            "current_period_end": None
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="webhook"
        )
        session.commit()
        
        status2 = get_subscription_status(session, TEST_STORE_ID)
        print(f"  After cancelled webhook: status={status2['status']}")
        assert status2['status'] == 'cancelled', "Active → cancelled webhook should become cancelled"
        
        print("\n  ✓ Pause vs cancellation correctly distinguished")
        print("\n✅ TEST 7 PASSED: Pause vs real cancellation handled correctly")
        return True


async def test_8_auto_resume_expired_pause():
    """Test 8: Auto-Resume Expired Pause"""
    print_separator("TEST 8: Auto-Resume Expired Pause")
    
    with Session(engine) as session:
        # Step 1: Set subscription to paused with pause_end in the past
        print("\n1. Setting subscription to 'paused' with expired pause_end...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'paused'
        subscription.pause_start = datetime.now(timezone.utc) - timedelta(days=14)
        subscription.pause_end = datetime.now(timezone.utc) - timedelta(days=1)  # Expired
        session.commit()
        
        paused_status = get_subscription_status(session, TEST_STORE_ID)
        print(f"  Pause end: {paused_status['pause_end']} (expired)")
        
        # Step 2: Query for expired pauses (simulating auto-resume job)
        print("\n2. Querying for expired pauses...")
        
        from sqlalchemy import text
        result = session.execute(text("""
            SELECT id, store_id, pause_end, status
            FROM subscriptions 
            WHERE status IN ('paused', 'pausing')
            AND pause_end <= NOW()
        """))
        
        expired = result.fetchall()
        found_expired = any(str(row[0]) == TEST_SUBSCRIPTION_ID for row in expired)
        
        print(f"  Found {len(expired)} expired pauses")
        print(f"  Test subscription found in expired list: {found_expired}")
        assert found_expired, "Test subscription should be found in expired list"
        
        # Step 3: Simulate auto-resume (resume the subscription)
        print("\n3. Simulating auto-resume...")
        
        shopify_data = {
            "id": TEST_SHOPIFY_SUB_ID,
            "status": "active",
            "name": "Test Plan",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "current_period_end": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        }
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="auto-resume"
        )
        session.commit()
        
        final_status = get_subscription_status(session, TEST_STORE_ID)
        print("\n  Final state:")
        print_subscription_status(final_status)
        
        assert final_status['status'] == 'active', "Status should be active after auto-resume"
        assert final_status['pause_start'] is None, "pause_start should be NULL"
        assert final_status['pause_end'] is None, "pause_end should be NULL"
        
        print("\n  ✓ Auto-resume handled expired pause correctly")
        print("\n✅ TEST 8 PASSED: Auto-resume expired pause works correctly")
        return True


async def test_9_status_query_updates():
    """Test 9: Status Query Updates"""
    print_separator("TEST 9: Status Query Updates")
    
    with Session(engine) as session:
        # Step 1: Set subscription to "pausing"
        print("\n1. Setting subscription to 'pausing'...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'pausing'
        subscription.pause_start = datetime.now(timezone.utc)
        subscription.pause_end = datetime.now(timezone.utc) + timedelta(days=7)
        session.commit()
        
        print("  Set status to 'pausing'")
        
        # Step 2: Query using updated status filters
        print("\n2. Querying with status filters...")
        
        # Query 1: status.in_(["active", "pausing"])
        sub1 = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status.in_(["active", "pausing"])
        ).first()
        
        print(f"  Query with status.in_(['active', 'pausing']): found={sub1 is not None}")
        assert sub1 is not None, "Should find subscription with 'pausing' status"
        
        # Query 2: status.in_(["paused", "pausing"])
        sub2 = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status.in_(["paused", "pausing"])
        ).first()
        
        print(f"  Query with status.in_(['paused', 'pausing']): found={sub2 is not None}")
        assert sub2 is not None, "Should find subscription with 'pausing' status"
        
        # Query 3: status == "pausing" (direct)
        sub3 = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID,
            Subscription.status == "pausing"
        ).first()
        
        print(f"  Query with status == 'pausing': found={sub3 is not None}")
        assert sub3 is not None, "Should find subscription with 'pausing' status"
        
        print("\n  ✓ All status queries work correctly with 'pausing'")
        print("\n✅ TEST 9 PASSED: Status query updates work correctly")
        return True


async def test_10_stuck_pausing_detection():
    """Test 10: Stuck 'Pausing' Detection"""
    print_separator("TEST 10: Stuck 'Pausing' Detection")
    
    with Session(engine) as session:
        # Step 1: Set subscription to "pausing" with old updated_at
        print("\n1. Setting subscription to 'pausing' with old updated_at...")
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        subscription.status = 'pausing'
        subscription.pause_start = datetime.now(timezone.utc)
        subscription.pause_end = datetime.now(timezone.utc) + timedelta(days=7)
        subscription.updated_at = datetime.now(timezone.utc) - timedelta(minutes=10)  # Old
        session.commit()
        
        print(f"  Set status to 'pausing', updated_at 10 minutes ago")
        
        # Step 2: Run monitoring query
        print("\n2. Running monitoring query for stuck 'pausing' subscriptions...")
        
        from sqlalchemy import text
        result = session.execute(text("""
            SELECT id, store_id, status, updated_at,
                   NOW() - updated_at as time_in_pausing
            FROM subscriptions 
            WHERE status = 'pausing'
            AND updated_at < NOW() - INTERVAL '5 minutes'
        """))
        
        stuck = result.fetchall()
        found_stuck = any(str(row[0]) == TEST_SUBSCRIPTION_ID for row in stuck)
        
        print(f"  Found {len(stuck)} stuck 'pausing' subscriptions")
        print(f"  Test subscription flagged as stuck: {found_stuck}")
        assert found_stuck, "Test subscription should be flagged as stuck"
        
        # Step 3: Show stuck subscription details
        for row in stuck:
            if str(row[0]) == TEST_SUBSCRIPTION_ID:
                print(f"  Stuck subscription: id={row[0]}, time_in_pausing={row[4]}")
        
        print("\n  ✓ Stuck 'pausing' detection works correctly")
        print("\n✅ TEST 10 PASSED: Stuck 'pausing' detection works correctly")
        return True


async def reset_test_data():
    """Reset test data to initial state"""
    print_separator("RESETTING TEST DATA")
    
    with Session(engine) as session:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == TEST_STORE_ID
        ).first()
        
        if subscription:
            subscription.status = 'active'
            subscription.pause_start = None
            subscription.pause_end = None
            session.commit()
            
            print(f"\n  Reset subscription {subscription.id} to active state")
            print("  ✓ Test data reset complete")
        else:
            print("\n  ⚠️ Subscription not found")


async def run_all_tests():
    """Run all tests"""
    print_separator("BILLING FIX TEST SUITE")
    print(f"\nTest Store ID: {TEST_STORE_ID}")
    print(f"Test Subscription ID: {TEST_SUBSCRIPTION_ID}")
    print(f"Test Shopify Sub ID: {TEST_SHOPIFY_SUB_ID}")
    
    results = []
    
    try:
        # Run tests
        results.append(("Test 1: Pause Flow", await test_1_pause_subscription_flow()))
        results.append(("Test 2: Resume Flow", await test_2_resume_subscription_flow()))
        results.append(("Test 3: Webhook Idempotency", await test_3_webhook_idempotency()))
        results.append(("Test 4: Resume During Pausing", await test_4_resume_during_pausing()))
        
        # Print summary
        print_separator("TEST SUMMARY")
        
        passed = sum(1 for _, result in results if result)
        failed = sum(1 for _, result in results if not result)
        
        for test_name, result in results:
            status = "✅ PASSED" if result else "❌ FAILED"
            print(f"  {status}: {test_name}")
        
        print(f"\n  Total: {passed} passed, {failed} failed")
        
        if failed == 0:
            print("\n🎉 ALL TESTS PASSED!")
        else:
            print(f"\n⚠️ {failed} TEST(S) FAILED")
        
        # Reset test data
        await reset_test_data()
        
    except Exception as e:
        print(f"\n❌ TEST SUITE FAILED: {e}")
        import traceback
        traceback.print_exc()
        
        # Try to reset even on failure
        try:
            await reset_test_data()
        except:
            pass
        
        return False
    
    return failed == 0


if __name__ == "__main__":
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
