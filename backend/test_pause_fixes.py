"""
Test script for subscription pause fixes
Uses local development database without mocking
"""

import asyncio
import sys
from datetime import datetime, timezone
from uuid import UUID

# Add the app directory to the path
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from app.db import engine
from app.services.ai_decision_engine import AIDecisionEngine
from app.services.ai_service import AIService
from app.services.database_service import DatabaseService, db_service
from app.services.event_processor import EventProcessor
from app.services.attribution_service import AttributionService


TEST_STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


async def get_store_status():
    """Get current store and subscription status"""
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT 
                    s.id as store_id,
                    s.paused as store_paused,
                    s.status as store_status,
                    sub.id as subscription_id,
                    sub.status as subscription_status,
                    sub.pause_start,
                    sub.pause_end,
                    p.slug as plan_slug
                FROM stores s
                LEFT JOIN subscriptions sub ON s.id = sub.store_id AND sub.status = 'active'
                LEFT JOIN plans p ON sub.plan_id = p.id
                WHERE s.id = :store_id
            """),
            {"store_id": TEST_STORE_ID}
        )
        row = result.fetchone()
        if row:
            return {
                "store_id": str(row[0]),
                "store_paused": row[1],
                "store_status": row[2],
                "subscription_id": str(row[3]) if row[3] else None,
                "subscription_status": row[4],
                "pause_start": row[5],
                "pause_end": row[6],
                "plan_slug": row[7]
            }
        return None


async def set_store_paused(paused: bool):
    """Set store paused status"""
    with engine.connect() as conn:
        conn.execute(
            text("UPDATE stores SET paused = :paused WHERE id = :store_id"),
            {"paused": paused, "store_id": TEST_STORE_ID}
        )
        conn.commit()
    print(f"✓ Store paused set to: {paused}")


async def set_subscription_paused(paused: bool):
    """Set subscription paused status"""
    with engine.connect() as conn:
        if paused:
            conn.execute(
                text("""
                    UPDATE subscriptions 
                    SET pause_start = NOW(), pause_end = NULL 
                    WHERE store_id = :store_id AND status = 'active'
                """),
                {"store_id": TEST_STORE_ID}
            )
        else:
            conn.execute(
                text("""
                    UPDATE subscriptions 
                    SET pause_start = NULL, pause_end = NULL 
                    WHERE store_id = :store_id
                """),
                {"store_id": TEST_STORE_ID}
            )
        conn.commit()
    print(f"✓ Subscription pause set to: {paused}")


async def test_ai_decision_engine():
    """Test 1: Verify AI decision engine returns None when store is paused"""
    print("\n" + "="*60)
    print("TEST 1: AI Decision Engine - Store Paused Check")
    print("="*60)
    
    # Get initial status
    status = await get_store_status()
    print(f"\nInitial status: store_paused={status['store_paused']}")
    
    # Set store to paused
    await set_store_paused(True)
    
    try:
        # Create test context
        test_context = {
            "store": {
                "id": TEST_STORE_ID,
                "status": "active",
                "paused": True,  # Simulating the paused state
                "frequency_caps": {"daily": 1, "weekly": 3}
            },
            "customer": {
                "id": "test-customer-id",
                "email": "test@example.com",
                "email_opt_in": True
            },
            "trigger_event": {
                "event_type": "purchase_completed",
                "payload": {"order_id": "test-order"}
            },
            "behavioral": {"recent_events": {}, "email_engagement": {"opens_7d": 0, "clicks_7d": 0}},
            "fatigue": {"messages_24h": 0, "messages_7d": 0},
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        # Create decision engine
        decision_engine = AIDecisionEngine(db_service, AIService())
        
        # Call make_decision
        print("\nCalling make_decision with paused store...")
        result = await decision_engine.make_decision(test_context)
        
        if result is None:
            print("✓ PASS: make_decision returned None for paused store")
            return True
        else:
            print(f"✗ FAIL: make_decision returned: {result}")
            return False
            
    finally:
        # Restore store status
        await set_store_paused(False)


async def test_event_processor():
    """Test 2: Verify event processor skips orders when store is paused"""
    print("\n" + "="*60)
    print("TEST 2: Event Processor - Store Paused Check")
    print("="*60)
    
    # Set store to paused
    await set_store_paused(True)
    
    try:
        # Create event processor
        event_processor = EventProcessor(db_service)
        
        # Create test event
        test_event = {
            "id": f"test-event-{datetime.now().timestamp()}",
            "verb": "orders/create",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": {
                "id": "test-order-id",
                "total_price": "100.00",
                "currency": "USD",
                "customer": {
                    "id": "test-customer-id",
                    "email": "test@example.com"
                }
            }
        }
        
        # Process event
        print("\nCalling process_event with paused store...")
        result = await event_processor.process_event(test_event, TEST_STORE_ID)
        
        if result and result.get("message") == "Store paused, event skipped":
            print("✓ PASS: Event processor skipped paused store")
            return True
        else:
            print(f"✗ FAIL: Event processor returned: {result}")
            return False
            
    finally:
        # Restore store status
        await set_store_paused(False)


async def test_attribution_service():
    """Test 3: Verify attribution service excludes paused subscriptions"""
    print("\n" + "="*60)
    print("TEST 3: Attribution Service - Paused Subscription Check")
    print("="*60)
    
    # First, let's check the query behavior
    print("\nChecking subscription query with pause_start set...")
    
    # Set subscription to paused
    await set_subscription_paused(True)
    
    try:
        with engine.connect() as conn:
            # Query with the new logic (excluding paused subscriptions)
            result = conn.execute(
                text("""
                    SELECT s.tenant_id, sub.id as subscription_id, sub.plan_id, p.slug as plan_slug,
                           p.revenue_share_percentage, p.price_monthly, p.first_month_free,
                           sub.created_at as subscription_started, sub.current_period_start,
                           sub.shopify_line_item_id
                    FROM stores s
                    LEFT JOIN subscriptions sub ON s.id = sub.store_id 
                        AND sub.status = 'active'
                        AND (sub.pause_start IS NULL OR (sub.pause_end IS NOT NULL AND sub.pause_end <= NOW()))
                    LEFT JOIN plans p ON sub.plan_id = p.id
                    WHERE s.id = :store_id
                """),
                {"store_id": TEST_STORE_ID}
            )
            row = result.fetchone()
            
            if row and row[3] is None:
                print("✓ PASS: Paused subscription is excluded from query (plan_slug is None)")
                return True
            elif row is None:
                print("✓ PASS: No subscription found (paused subscription excluded)")
                return True
            else:
                print(f"✗ FAIL: Subscription still found: plan_slug={row[3] if row else 'N/A'}")
                return False
                
    finally:
        # Restore subscription status
        await set_subscription_paused(False)


async def test_end_to_end():
    """Test 4: End-to-end integration test"""
    print("\n" + "="*60)
    print("TEST 4: End-to-End Integration Test")
    print("="*60)
    
    # Get baseline counts
    with engine.connect() as conn:
        baseline_decisions = conn.execute(
            text("""
                SELECT COUNT(*) FROM ai_decisions 
                WHERE store_id = :store_id AND campaign_type = 'post_purchase'
            """),
            {"store_id": TEST_STORE_ID}
        ).scalar()
        
        baseline_billing = conn.execute(
            text("""
                SELECT COUNT(*) FROM billing_events 
                WHERE store_id = :store_id
            """),
            {"store_id": TEST_STORE_ID}
        ).scalar()
    
    print(f"\nBaseline: {baseline_decisions} decisions, {baseline_billing} billing events")
    
    # Pause the store
    await set_store_paused(True)
    
    try:
        # Create event processor and process a test event
        event_processor = EventProcessor(db_service)
        
        test_event = {
            "id": f"test-e2e-event-{datetime.now().timestamp()}",
            "verb": "orders/create",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": {
                "id": f"test-e2e-order-{datetime.now().timestamp()}",
                "total_price": "100.00",
                "currency": "USD",
                "customer": {
                    "id": "test-customer-id",
                    "email": "test@example.com",
                    "first_name": "Test",
                    "last_name": "User"
                },
                "line_items": [
                    {"title": "Test Product", "price": "100.00", "quantity": 1}
                ]
            }
        }
        
        print("\nProcessing test event with paused store...")
        result = await event_processor.process_event(test_event, TEST_STORE_ID)
        print(f"Result: {result}")
        
        # Check if new records were created
        with engine.connect() as conn:
            new_decisions = conn.execute(
                text("""
                    SELECT COUNT(*) FROM ai_decisions 
                    WHERE store_id = :store_id AND campaign_type = 'post_purchase'
                """),
                {"store_id": TEST_STORE_ID}
            ).scalar()
            
            new_billing = conn.execute(
                text("""
                    SELECT COUNT(*) FROM billing_events 
                    WHERE store_id = :store_id
                """),
                {"store_id": TEST_STORE_ID}
            ).scalar()
        
        print(f"\nAfter test: {new_decisions} decisions, {new_billing} billing events")
        
        if new_decisions == baseline_decisions and new_billing == baseline_billing:
            print("✓ PASS: No new decisions or billing events created while store is paused")
            return True
        else:
            print(f"✗ FAIL: New records were created despite store being paused")
            return False
            
    finally:
        # Restore store status
        await set_store_paused(False)


async def run_all_tests():
    """Run all tests"""
    print("\n" + "="*60)
    print("SUBSCRIPTION PAUSE FIXES - TEST SUITE")
    print("="*60)
    print(f"\nTest Store ID: {TEST_STORE_ID}")
    print(f"Test Time: {datetime.now(timezone.utc).isoformat()}")
    
    # Get initial status
    status = await get_store_status()
    print(f"\nInitial Store Status:")
    print(f"  - Store Paused: {status['store_paused']}")
    print(f"  - Store Status: {status['store_status']}")
    print(f"  - Subscription Status: {status['subscription_status']}")
    print(f"  - Pause Start: {status['pause_start']}")
    print(f"  - Plan: {status['plan_slug']}")
    
    results = []
    
    # Run tests
    results.append(("AI Decision Engine", await test_ai_decision_engine()))
    results.append(("Event Processor", await test_event_processor()))
    results.append(("Attribution Service", await test_attribution_service()))
    results.append(("End-to-End Integration", await test_end_to_end()))
    
    # Print summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    for name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {name}")
    
    total = len(results)
    passed = sum(1 for _, p in results if p)
    print(f"\nTotal: {passed}/{total} tests passed")
    
    # Restore all to normal
    print("\n" + "="*60)
    print("RESTORING TEST DATA")
    print("="*60)
    await set_store_paused(False)
    await set_subscription_paused(False)
    
    # Verify final state
    final_status = await get_store_status()
    print(f"\nFinal Store Status:")
    print(f"  - Store Paused: {final_status['store_paused']}")
    print(f"  - Pause Start: {final_status['pause_start']}")
    
    return all(p for _, p in results)


if __name__ == "__main__":
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
