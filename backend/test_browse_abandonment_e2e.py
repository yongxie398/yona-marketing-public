#!/usr/bin/env python3
"""
Browse Abandonment End-to-End Test
Tests the browse abandonment functionality using local development database (no mocking)
"""

import asyncio
import sys
import os
from datetime import datetime, timezone
from uuid import UUID, uuid4

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text, inspect
from sqlalchemy.orm import Session
from app.db import engine
from app.services.event_processor import EventProcessor
from app.services.product_view_tracker import product_view_tracker
from app.services.database_service import DatabaseService

# Test configuration
TEST_STORE_ID = None
TEST_CUSTOMER_ID = None
TEST_EVENT_IDS = []


def print_step(step_num, description):
    print(f"\n{'='*60}")
    print(f"Step {step_num}: {description}")
    print('='*60)


def print_success(message):
    print(f"  ✓ {message}")


def print_error(message):
    print(f"  ✗ {message}")


def print_info(message):
    print(f"  ℹ {message}")


TEST_CUSTOMER_EXTERNAL_ID = "test_customer_12345"


async def setup_test_data():
    """Setup test store and customer"""
    global TEST_STORE_ID, TEST_CUSTOMER_ID
    
    with Session(engine) as session:
        # Check if test store exists
        result = session.execute(
            text("SELECT id FROM stores WHERE name LIKE 'Test Store%' LIMIT 1")
        )
        store_row = result.fetchone()
        
        if store_row:
            TEST_STORE_ID = str(store_row[0])
            print_success(f"Found existing test store: {TEST_STORE_ID}")
        else:
            # Create test store
            TEST_STORE_ID = str(uuid4())
            session.execute(
                text("""
                    INSERT INTO stores (id, name, platform, status, created_at, updated_at)
                    VALUES (:id, 'Test Store Browse Abandonment', 'shopify', 'active', NOW(), NOW())
                """),
                {"id": TEST_STORE_ID}
            )
            session.commit()
            print_success(f"Created test store: {TEST_STORE_ID}")
        
        # Check if test customer exists with external_customer_id
        result = session.execute(
            text("SELECT id FROM customers WHERE store_id = :store_id AND external_customer_id = :external_id LIMIT 1"),
            {"store_id": TEST_STORE_ID, "external_id": TEST_CUSTOMER_EXTERNAL_ID}
        )
        customer_row = result.fetchone()
        
        if customer_row:
            TEST_CUSTOMER_ID = str(customer_row[0])
            print_success(f"Found existing test customer: {TEST_CUSTOMER_ID}")
        else:
            # Create test customer with external_customer_id
            TEST_CUSTOMER_ID = str(uuid4())
            session.execute(
                text("""
                    INSERT INTO customers (id, store_id, external_customer_id, email, first_name, last_name, created_at, updated_at)
                    VALUES (:id, :store_id, :external_id, 'test_browse@example.com', 'Test', 'Customer', NOW(), NOW())
                """),
                {"id": TEST_CUSTOMER_ID, "store_id": TEST_STORE_ID, "external_id": TEST_CUSTOMER_EXTERNAL_ID}
            )
            session.commit()
            print_success(f"Created test customer: {TEST_CUSTOMER_ID} (external_id: {TEST_CUSTOMER_EXTERNAL_ID})")


async def cleanup_test_data():
    """Cleanup test data"""
    print_step(8, "Cleanup")
    
    with Session(engine) as session:
        # Delete test events
        for event_id in TEST_EVENT_IDS:
            session.execute(
                text("DELETE FROM events WHERE id = :id"),
                {"id": event_id}
            )
        print_success(f"Deleted {len(TEST_EVENT_IDS)} test events")
        
        # Delete test sessions
        session.execute(
            text("DELETE FROM product_view_sessions WHERE customer_id = :customer_id"),
            {"customer_id": TEST_CUSTOMER_ID}
        )
        print_success("Deleted test sessions from product_view_sessions")
        
        session.commit()


async def verify_database_setup():
    """Step 1: Verify database setup"""
    print_step(1, "Database Setup")
    
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    required_tables = ['stores', 'customers', 'events', 'product_view_sessions']
    for table in required_tables:
        if table in tables:
            print_success(f"Table '{table}' exists")
        else:
            print_error(f"Table '{table}' NOT FOUND")
            return False
    
    await setup_test_data()
    
    if TEST_STORE_ID and TEST_CUSTOMER_ID:
        print_success("Test data ready")
        return True
    else:
        print_error("Failed to setup test data")
        return False


async def send_product_view_event(event_id, product_id, product_title="Test Product"):
    """Send a product view event"""
    event_data = {
        "id": event_id,
        "verb": "product_view",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "customer": {
            "id": TEST_CUSTOMER_EXTERNAL_ID
        },
        "payload": {
            "product": {
                "id": product_id,
                "title": product_title
            }
        }
    }
    
    db_service = DatabaseService()
    processor = EventProcessor(db_service)
    
    result = await processor.process_event(event_data, TEST_STORE_ID)
    return result


async def test_first_product_view():
    """Step 2: Send first product view event"""
    print_step(2, "Send First Product View")
    
    event_id = str(uuid4())
    TEST_EVENT_IDS.append(event_id)
    
    result = await send_product_view_event(event_id, "product_001", "Test Product 1")
    
    if result.get("success"):
        print_success(f"Event processed: {event_id[:8]}...")
        print_info(f"Event ID stored: {result.get('event_id')}")
    else:
        print_error(f"Event processing failed: {result}")
        return False
    
    return True


async def verify_session_created():
    """Step 3: Verify product view session created"""
    print_step(3, "Verify Session Created")
    
    count = await product_view_tracker.get_session_product_count(
        UUID(TEST_CUSTOMER_ID), UUID(TEST_STORE_ID)
    )
    
    if count >= 1:
        print_success(f"Session exists with {count} product(s)")
    else:
        print_error("No session found or product count is 0")
        return False
    
    # Get session details
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT product_ids, session_started_at, last_activity_at
                FROM product_view_sessions
                WHERE customer_id = :customer_id AND store_id = :store_id
                ORDER BY last_activity_at DESC
                LIMIT 1
            """),
            {"customer_id": TEST_CUSTOMER_ID, "store_id": TEST_STORE_ID}
        )
        row = result.fetchone()
        
        if row:
            product_ids = row[0]
            print_success(f"Products in session: {product_ids}")
            print_info(f"Session started: {row[1]}")
            print_info(f"Last activity: {row[2]}")
            return True
        else:
            print_error("No session record found")
            return False


async def test_second_product_view():
    """Step 4: Send second product view event"""
    print_step(4, "Send Second Product View (Different Product)")
    
    event_id = str(uuid4())
    TEST_EVENT_IDS.append(event_id)
    
    result = await send_product_view_event(event_id, "product_002", "Test Product 2")
    
    if result.get("success"):
        print_success(f"Event processed: {event_id[:8]}...")
    else:
        print_error(f"Event processing failed: {result}")
        return False
    
    return True


async def verify_two_products():
    """Step 5: Verify session has 2 products"""
    print_step(5, "Verify Session Has 2 Products")
    
    count = await product_view_tracker.get_session_product_count(
        UUID(TEST_CUSTOMER_ID), UUID(TEST_STORE_ID)
    )
    
    if count == 2:
        print_success(f"Product count: {count}")
    elif count > 2:
        print_info(f"Product count: {count} (more than expected)")
    else:
        print_error(f"Product count: {count} (expected 2)")
        return False
    
    # Get session details
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT product_ids
                FROM product_view_sessions
                WHERE customer_id = :customer_id AND store_id = :store_id
                ORDER BY last_activity_at DESC
                LIMIT 1
            """),
            {"customer_id": TEST_CUSTOMER_ID, "store_id": TEST_STORE_ID}
        )
        row = result.fetchone()
        
        if row:
            product_ids = row[0]
            print_success(f"Unique products: {product_ids}")
            return True
        else:
            print_error("No session record found")
            return False


async def test_browse_abandonment_eligibility():
    """Step 6: Test browse abandonment eligibility"""
    print_step(6, "Test Browse Abandonment Eligibility")
    
    # Test Rule 3 by checking product count
    try:
        # Get product count directly
        product_count = await product_view_tracker.get_session_product_count(
            UUID(TEST_CUSTOMER_ID), UUID(TEST_STORE_ID)
        )
        
        print_info(f"Product count from tracker: {product_count}")
        
        if product_count >= 2:
            print_success(f"Rule 3 PASSED: {product_count} products viewed (minimum 2 required)")
            print_success("Browse abandonment is ELIGIBLE")
            return True
        else:
            print_error(f"Rule 3 FAILED: Only {product_count} products viewed (minimum 2 required)")
            return False
            
    except Exception as e:
        print_error(f"Error checking eligibility: {e}")
        return False


async def test_duplicate_product_view():
    """Step 7: Test duplicate product view (same product)"""
    print_step(7, "Test Duplicate Product View (Same Product)")
    
    # Get current count before adding duplicate
    count_before = await product_view_tracker.get_session_product_count(
        UUID(TEST_CUSTOMER_ID), UUID(TEST_STORE_ID)
    )
    print_info(f"Product count before duplicate: {count_before}")
    
    # Send event for same product (product_001)
    event_id = str(uuid4())
    TEST_EVENT_IDS.append(event_id)
    
    result = await send_product_view_event(event_id, "product_001", "Test Product 1")
    
    if result.get("success"):
        print_success(f"Event processed: {event_id[:8]}...")
    else:
        print_error(f"Event processing failed: {result}")
        return False
    
    # Verify count hasn't increased
    count_after = await product_view_tracker.get_session_product_count(
        UUID(TEST_CUSTOMER_ID), UUID(TEST_STORE_ID)
    )
    print_info(f"Product count after duplicate: {count_after}")
    
    if count_after == count_before:
        print_success("No duplicate added - product count unchanged")
        return True
    else:
        print_error(f"Product count changed from {count_before} to {count_after}")
        return False


async def run_all_tests():
    """Run all test steps"""
    print("\n" + "="*60)
    print("Browse Abandonment End-to-End Test")
    print("="*60)
    
    results = []
    
    # Step 1: Database Setup
    results.append(("Database Setup", await verify_database_setup()))
    
    if not results[-1][1]:
        print("\n" + "="*60)
        print("TESTS ABORTED: Database setup failed")
        print("="*60)
        return results
    
    # Step 2: First Product View
    results.append(("First Product View", await test_first_product_view()))
    
    # Step 3: Verify Session Created
    results.append(("Session Created", await verify_session_created()))
    
    # Step 4: Second Product View
    results.append(("Second Product View", await test_second_product_view()))
    
    # Step 5: Verify Two Products
    results.append(("Two Products", await verify_two_products()))
    
    # Step 6: Browse Abandonment Eligibility
    results.append(("Browse Abandonment Eligibility", await test_browse_abandonment_eligibility()))
    
    # Step 7: Duplicate Product View
    results.append(("Duplicate Product View", await test_duplicate_product_view()))
    
    # Step 8: Cleanup
    await cleanup_test_data()
    results.append(("Cleanup", True))
    
    return results


def print_summary(results):
    """Print test summary"""
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)
    
    passed = sum(1 for _, result in results if result)
    failed = sum(1 for _, result in results if not result)
    
    for test_name, result in results:
        status = "✓ PASSED" if result else "✗ FAILED"
        print(f"  {status}: {test_name}")
    
    print("-"*60)
    print(f"Total: {passed} passed, {failed} failed")
    
    if failed == 0:
        print("\n🎉 ALL TESTS PASSED!")
    else:
        print(f"\n⚠️  {failed} test(s) failed")
    
    print("="*60)


if __name__ == "__main__":
    try:
        results = asyncio.run(run_all_tests())
        print_summary(results)
        
        # Exit with appropriate code
        all_passed = all(result for _, result in results)
        sys.exit(0 if all_passed else 1)
        
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nUnexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
