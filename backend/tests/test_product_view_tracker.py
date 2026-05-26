"""
Product View Session Tracker Tests

Tests for ProductViewSessionTracker covering:
- Session tracking with multiple product views
- Session expiration (1-hour window)
- Session clearing on add to cart
- get_session_product_count()
- add_product_view()
"""

import pytest
import pytest_asyncio
from uuid import uuid4, UUID
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.product_view_tracker import (
    ProductViewSessionTracker,
    product_view_tracker
)
from app.db import engine


# ==================== TEST FIXTURES ====================

@pytest.fixture(scope="function")
def test_store() -> Dict[str, Any]:
    """Create a test store in the database"""
    store_id = uuid4()
    store_name = f"Test Store {store_id.hex[:8]}"
    
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                INSERT INTO stores (id, name, platform, status, created_at)
                VALUES (:id, :name, 'shopify', 'active', NOW())
                ON CONFLICT (id) DO NOTHING
                RETURNING id
            """),
            {"id": str(store_id), "name": store_name}
        )
        conn.commit()
        
        if result.rowcount == 0:
            result = conn.execute(
                text("SELECT id FROM stores WHERE name = :name"),
                {"name": store_name}
            )
            store_id = UUID(result.fetchone()[0])
    
    yield {"id": store_id, "name": store_name}
    
    # Cleanup
    with engine.connect() as conn:
        conn.execute(
            text("DELETE FROM product_view_sessions WHERE store_id = :store_id"),
            {"store_id": str(store_id)}
        )
        conn.execute(
            text("DELETE FROM customers WHERE store_id = :store_id"),
            {"store_id": str(store_id)}
        )
        conn.execute(
            text("DELETE FROM stores WHERE id = :store_id"),
            {"store_id": str(store_id)}
        )
        conn.commit()


@pytest.fixture(scope="function")
def test_customer(test_store) -> Dict[str, Any]:
    """Create a test customer in the database"""
    customer_id = uuid4()
    customer_email = f"test_{customer_id.hex[:8]}@example.com"
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO customers (id, store_id, email, first_name, last_name, created_at, updated_at)
                VALUES (:id, :store_id, :email, 'Test', 'Customer', NOW(), NOW())
                ON CONFLICT (id) DO NOTHING
            """),
            {
                "id": str(customer_id),
                "store_id": str(test_store["id"]),
                "email": customer_email
            }
        )
        conn.commit()
    
    yield {"id": customer_id, "email": customer_email, "store_id": test_store["id"]}


@pytest.fixture
def tracker() -> ProductViewSessionTracker:
    """Provide the ProductViewSessionTracker class"""
    return ProductViewSessionTracker()


@pytest.fixture
def test_customer_id(test_customer) -> UUID:
    """Get test customer ID from fixture"""
    return test_customer["id"]


@pytest.fixture
def test_store_id(test_store) -> UUID:
    """Get test store ID from fixture"""
    return test_store["id"]


# ==================== HELPER FUNCTIONS ====================

async def cleanup_sessions(customer_id: UUID, store_id: UUID):
    """Clean up test sessions"""
    with engine.connect() as conn:
        conn.execute(
            text("DELETE FROM product_view_sessions WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(customer_id), "store_id": str(store_id)}
        )
        conn.commit()


def create_expired_session_directly(customer_id: UUID, store_id: UUID, product_ids: List[str] = None):
    """Create an expired session directly in the database"""
    if product_ids is None:
        product_ids = ["product_1"]
    
    import json
    expired_time = datetime.utcnow() - timedelta(hours=2)  # 2 hours ago (beyond 1-hour window)
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO product_view_sessions 
                (id, customer_id, store_id, session_started_at, last_activity_at, product_ids)
                VALUES (gen_random_uuid(), :customer_id, :store_id, :session_started_at, :last_activity_at, :product_ids)
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id),
                "session_started_at": expired_time,
                "last_activity_at": expired_time,
                "product_ids": json.dumps(product_ids)
            }
        )
        conn.commit()


# ==================== SESSION WINDOW TESTS ====================

def test_session_window_constant(tracker):
    """Test that session window is 60 minutes"""
    assert tracker.SESSION_WINDOW_MINUTES == 60


def test_get_session_window(tracker):
    """Test _get_session_window returns correct timedelta"""
    window = tracker._get_session_window()
    assert window == timedelta(minutes=60)


# ==================== GET_OR_CREATE_SESSION TESTS ====================

@pytest.mark.asyncio
async def test_get_or_create_session_creates_new(tracker, test_customer_id, test_store_id):
    """Test that get_or_create_session creates a new session when none exists"""
    session = await tracker.get_or_create_session(test_customer_id, test_store_id)
    
    assert session is not None
    assert "id" in session
    assert session["customer_id"] == str(test_customer_id)
    assert session["store_id"] == str(test_store_id)
    assert "session_started_at" in session
    assert "last_activity_at" in session
    assert "product_ids" in session
    assert isinstance(session["product_ids"], list)
    assert len(session["product_ids"]) == 0
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_or_create_session_returns_existing(tracker, test_customer_id, test_store_id):
    """Test that get_or_create_session returns existing active session"""
    # Create first session
    session1 = await tracker.get_or_create_session(test_customer_id, test_store_id)
    session1_id = session1["id"]
    
    # Get session again - should return same session
    session2 = await tracker.get_or_create_session(test_customer_id, test_store_id)
    
    assert session2["id"] == session1_id
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_or_create_session_creates_new_when_expired(tracker, test_customer_id, test_store_id):
    """Test that a new session is created when existing one is expired"""
    # Create an expired session directly
    create_expired_session_directly(test_customer_id, test_store_id, ["product_1"])
    
    # Get or create session - should create new one since old is expired
    session = await tracker.get_or_create_session(test_customer_id, test_store_id)
    
    assert session is not None
    assert len(session["product_ids"]) == 0  # New session should have empty product list
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== ADD_PRODUCT_VIEW TESTS ====================

@pytest.mark.asyncio
async def test_add_product_view_new_session(tracker, test_customer_id, test_store_id):
    """Test adding product view creates new session"""
    result = await tracker.add_product_view(test_customer_id, test_store_id, "product_123")
    
    assert result is not None
    assert result["customer_id"] == str(test_customer_id)
    assert result["store_id"] == str(test_store_id)
    assert result["product_id"] == "product_123"
    assert result["is_new_product"] is True
    assert result["total_products_viewed"] == 1
    assert "product_123" in result["product_ids"]
    assert "session_id" in result
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_add_product_view_multiple_products(tracker, test_customer_id, test_store_id):
    """Test adding multiple product views to same session"""
    # Add first product
    result1 = await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    assert result1["total_products_viewed"] == 1
    assert result1["is_new_product"] is True
    
    # Add second product
    result2 = await tracker.add_product_view(test_customer_id, test_store_id, "product_2")
    assert result2["total_products_viewed"] == 2
    assert result2["is_new_product"] is True
    assert "product_1" in result2["product_ids"]
    assert "product_2" in result2["product_ids"]
    
    # Add third product
    result3 = await tracker.add_product_view(test_customer_id, test_store_id, "product_3")
    assert result3["total_products_viewed"] == 3
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_add_product_view_duplicate_product(tracker, test_customer_id, test_store_id):
    """Test adding same product twice only counts once"""
    # Add product first time
    result1 = await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    assert result1["is_new_product"] is True
    assert result1["total_products_viewed"] == 1
    
    # Add same product again
    result2 = await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    assert result2["is_new_product"] is False  # Not a new product
    assert result2["total_products_viewed"] == 1  # Count should not increase
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_add_product_view_updates_activity_time(tracker, test_customer_id, test_store_id):
    """Test that adding product view updates last_activity_at"""
    from datetime import timezone
    
    # Create initial session
    session1 = await tracker.get_or_create_session(test_customer_id, test_store_id)
    initial_activity = session1["last_activity_at"]
    
    # Wait a tiny bit and add product view
    import asyncio
    await asyncio.sleep(0.1)
    
    result = await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    updated_activity = result["last_activity_at"]
    
    # Activity time should be updated
    # Handle both timezone-aware and naive datetimes
    if initial_activity.tzinfo is None and updated_activity.tzinfo is not None:
        initial_activity = initial_activity.replace(tzinfo=timezone.utc)
    elif initial_activity.tzinfo is not None and updated_activity.tzinfo is None:
        updated_activity = updated_activity.replace(tzinfo=timezone.utc)
    
    assert updated_activity > initial_activity
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== GET_SESSION_PRODUCT_COUNT TESTS ====================

@pytest.mark.asyncio
async def test_get_session_product_count_no_session(tracker, test_customer_id, test_store_id):
    """Test get_session_product_count returns 0 when no session exists"""
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    
    assert count == 0


@pytest.mark.asyncio
async def test_get_session_product_count_with_products(tracker, test_customer_id, test_store_id):
    """Test get_session_product_count returns correct count"""
    # Add some products
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_2")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_3")
    
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    
    assert count == 3
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_session_product_count_expired_session(tracker, test_customer_id, test_store_id):
    """Test get_session_product_count returns 0 for expired session"""
    # Create expired session
    create_expired_session_directly(test_customer_id, test_store_id, ["product_1", "product_2"])
    
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    
    assert count == 0  # Expired session should not count
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_session_product_count_duplicate_products(tracker, test_customer_id, test_store_id):
    """Test that duplicate products are not double-counted"""
    # Add same product multiple times
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    
    assert count == 1  # Should only count unique products
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== CLEAR_SESSION TESTS ====================

@pytest.mark.asyncio
async def test_clear_session_success(tracker, test_customer_id, test_store_id):
    """Test clearing an active session"""
    # Create a session with products
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_2")
    
    # Clear the session
    result = await tracker.clear_session(test_customer_id, test_store_id)
    
    assert result["status"] == "cleared"
    assert result["customer_id"] == str(test_customer_id)
    assert result["store_id"] == str(test_store_id)
    assert result["products_viewed"] == 2
    assert "product_1" in result["product_ids"]
    assert "product_2" in result["product_ids"]
    assert "session_id" in result
    assert "session_duration_minutes" in result
    
    # Verify session is actually cleared
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 0
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_clear_session_no_session(tracker, test_customer_id, test_store_id):
    """Test clearing when no session exists"""
    result = await tracker.clear_session(test_customer_id, test_store_id)
    
    assert result["status"] == "no_session"
    assert result["customer_id"] == str(test_customer_id)
    assert result["store_id"] == str(test_store_id)
    assert "message" in result


@pytest.mark.asyncio
async def test_clear_session_expired_session(tracker, test_customer_id, test_store_id):
    """Test clearing an expired session returns no_session"""
    # Create expired session
    create_expired_session_directly(test_customer_id, test_store_id, ["product_1"])
    
    # Try to clear - should return no_session since it's expired
    result = await tracker.clear_session(test_customer_id, test_store_id)
    
    assert result["status"] == "no_session"
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== GET_SESSION_DETAILS TESTS ====================

@pytest.mark.asyncio
async def test_get_session_details_no_session(tracker, test_customer_id, test_store_id):
    """Test get_session_details returns None when no session exists"""
    details = await tracker.get_session_details(test_customer_id, test_store_id)
    
    assert details is None


@pytest.mark.asyncio
async def test_get_session_details_with_session(tracker, test_customer_id, test_store_id):
    """Test get_session_details returns full session info"""
    # Create session with products
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_2")
    
    details = await tracker.get_session_details(test_customer_id, test_store_id)
    
    assert details is not None
    assert "id" in details
    assert details["customer_id"] == str(test_customer_id)
    assert details["store_id"] == str(test_store_id)
    assert details["product_count"] == 2
    assert len(details["product_ids"]) == 2
    assert "session_started_at" in details
    assert "last_activity_at" in details
    assert "session_duration_minutes" in details
    assert "time_since_last_activity_minutes" in details
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_session_details_expired_session(tracker, test_customer_id, test_store_id):
    """Test get_session_details returns None for expired session"""
    # Create expired session
    create_expired_session_directly(test_customer_id, test_store_id, ["product_1"])
    
    details = await tracker.get_session_details(test_customer_id, test_store_id)
    
    assert details is None
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== CLEANUP_EXPIRED_SESSIONS TESTS ====================

@pytest.mark.asyncio
async def test_cleanup_expired_sessions(tracker, test_customer_id, test_store_id):
    """Test cleanup of expired sessions"""
    # Create expired session
    create_expired_session_directly(test_customer_id, test_store_id, ["product_1"])
    
    # Run cleanup
    result = await tracker.cleanup_expired_sessions(older_than_hours=1)
    
    assert result["status"] == "success"
    assert result["deleted_count"] >= 1
    assert result["older_than_hours"] == 1
    
    # Verify session is gone
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 0
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_by_store(tracker, test_customer_id, test_store_id):
    """Test cleanup of expired sessions for specific store"""
    # Create expired session
    create_expired_session_directly(test_customer_id, test_store_id, ["product_1"])
    
    # Run cleanup for specific store
    result = await tracker.cleanup_expired_sessions(
        store_id=test_store_id,
        older_than_hours=1
    )
    
    assert result["status"] == "success"
    assert result["store_id"] == str(test_store_id)
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_no_expired(tracker, test_customer_id, test_store_id):
    """Test cleanup when no expired sessions exist"""
    # Create active session (not expired)
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    
    # Run cleanup - should not delete active session
    result = await tracker.cleanup_expired_sessions(older_than_hours=1)
    
    # Active session should still exist
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 1
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== SESSION EXPIRATION TESTS ====================

@pytest.mark.asyncio
async def test_session_expiration_boundary(tracker, test_customer_id, test_store_id):
    """Test session expiration at 1-hour boundary"""
    import json
    
    # Create session at exact boundary (59 minutes ago - should be active)
    almost_expired = datetime.utcnow() - timedelta(minutes=59)
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO product_view_sessions 
                (id, customer_id, store_id, session_started_at, last_activity_at, product_ids)
                VALUES (gen_random_uuid(), :customer_id, :store_id, :session_started_at, :last_activity_at, :product_ids)
            """),
            {
                "customer_id": str(test_customer_id),
                "store_id": str(test_store_id),
                "session_started_at": almost_expired,
                "last_activity_at": almost_expired,
                "product_ids": json.dumps(["product_1"])
            }
        )
        conn.commit()
    
    # Should still be active (59 minutes < 60 minutes)
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 1
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_session_expired_past_boundary(tracker, test_customer_id, test_store_id):
    """Test session is expired past 1-hour boundary"""
    import json
    
    # Create session at 61 minutes ago - should be expired
    expired_time = datetime.utcnow() - timedelta(minutes=61)
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO product_view_sessions 
                (id, customer_id, store_id, session_started_at, last_activity_at, product_ids)
                VALUES (gen_random_uuid(), :customer_id, :store_id, :session_started_at, :last_activity_at, :product_ids)
            """),
            {
                "customer_id": str(test_customer_id),
                "store_id": str(test_store_id),
                "session_started_at": expired_time,
                "last_activity_at": expired_time,
                "product_ids": json.dumps(["product_1"])
            }
        )
        conn.commit()
    
    # Should be expired (61 minutes > 60 minutes)
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 0
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


# ==================== INTEGRATION TESTS ====================

@pytest.mark.asyncio
async def test_full_session_lifecycle(tracker, test_customer_id, test_store_id):
    """Test the complete session lifecycle"""
    # Step 1: No session initially
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 0
    
    # Step 2: View products
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_2")
    await tracker.add_product_view(test_customer_id, test_store_id, "product_3")
    
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 3
    
    # Step 3: View same product again (should not increase count)
    await tracker.add_product_view(test_customer_id, test_store_id, "product_1")
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 3  # Still 3, not 4
    
    # Step 4: Clear session (simulating add to cart)
    result = await tracker.clear_session(test_customer_id, test_store_id)
    assert result["status"] == "cleared"
    assert result["products_viewed"] == 3
    
    # Step 5: Verify session is cleared
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 0
    
    # Step 6: New session after clearing
    await tracker.add_product_view(test_customer_id, test_store_id, "product_4")
    count = await tracker.get_session_product_count(test_customer_id, test_store_id)
    assert count == 1
    
    # Cleanup
    await cleanup_sessions(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_multiple_customers_isolated_sessions(tracker, test_store_id):
    """Test that different customers have isolated sessions"""
    # Create two customers
    customer1_id = uuid4()
    customer2_id = uuid4()
    
    with engine.connect() as conn:
        for cust_id in [customer1_id, customer2_id]:
            conn.execute(
                text("""
                    INSERT INTO customers (id, store_id, email, first_name, last_name, created_at, updated_at)
                    VALUES (:id, :store_id, :email, 'Test', 'Customer', NOW(), NOW())
                    ON CONFLICT (id) DO NOTHING
                """),
                {
                    "id": str(cust_id),
                    "store_id": str(test_store_id),
                    "email": f"test_{cust_id.hex[:8]}@example.com"
                }
            )
        conn.commit()
    
    try:
        # Add products for customer 1
        await tracker.add_product_view(customer1_id, test_store_id, "product_a")
        await tracker.add_product_view(customer1_id, test_store_id, "product_b")
        
        # Add products for customer 2
        await tracker.add_product_view(customer2_id, test_store_id, "product_c")
        
        # Verify isolated counts
        count1 = await tracker.get_session_product_count(customer1_id, test_store_id)
        count2 = await tracker.get_session_product_count(customer2_id, test_store_id)
        
        assert count1 == 2
        assert count2 == 1
        
        # Clear customer 1's session
        await tracker.clear_session(customer1_id, test_store_id)
        
        # Verify customer 2's session is unaffected
        count1 = await tracker.get_session_product_count(customer1_id, test_store_id)
        count2 = await tracker.get_session_product_count(customer2_id, test_store_id)
        
        assert count1 == 0
        assert count2 == 1
        
    finally:
        # Cleanup
        await cleanup_sessions(customer1_id, test_store_id)
        await cleanup_sessions(customer2_id, test_store_id)
        with engine.connect() as conn:
            conn.execute(
                text("DELETE FROM customers WHERE id IN (:id1, :id2)"),
                {"id1": str(customer1_id), "id2": str(customer2_id)}
            )
            conn.commit()


@pytest.mark.asyncio
async def test_singleton_instance():
    """Test that singleton instance is properly initialized"""
    from app.services.product_view_tracker import product_view_tracker
    
    assert product_view_tracker is not None


# ==================== MAIN EXECUTION ====================

if __name__ == "__main__":
    """Run all tests"""
    pytest.main([__file__, "-v", "--tb=short"])
