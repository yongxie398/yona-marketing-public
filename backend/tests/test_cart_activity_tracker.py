"""
Cart Activity Tracker Tests

Tests for CartActivityTracker covering:
- Cart activity tracking
- Inactivity detection (is_cart_inactive_for)
- Activity clearing on checkout/purchase
- get_last_activity()
- record_cart_activity()
"""

import pytest
import pytest_asyncio
from uuid import uuid4, UUID
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.cart_activity_tracker import (
    CartActivityTracker,
    cart_activity_tracker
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
            text("DELETE FROM cart_activity WHERE store_id = :store_id"),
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
def tracker() -> CartActivityTracker:
    """Provide the CartActivityTracker class"""
    return CartActivityTracker()


@pytest.fixture
def test_customer_id(test_customer) -> UUID:
    """Get test customer ID from fixture"""
    return test_customer["id"]


@pytest.fixture
def test_store_id(test_store) -> UUID:
    """Get test store ID from fixture"""
    return test_store["id"]


# ==================== HELPER FUNCTIONS ====================

async def cleanup_cart_activity(customer_id: UUID, store_id: UUID):
    """Clean up test cart activity records"""
    with engine.connect() as conn:
        conn.execute(
            text("DELETE FROM cart_activity WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(customer_id), "store_id": str(store_id)}
        )
        conn.commit()


def create_activity_record_directly(
    customer_id: UUID,
    store_id: UUID,
    last_activity_at: datetime,
    cart_token: Optional[str] = None
):
    """Create a cart activity record directly in the database"""
    from datetime import timezone
    
    # Ensure datetime is timezone-aware for database consistency
    if last_activity_at.tzinfo is None:
        last_activity_at = last_activity_at.replace(tzinfo=timezone.utc)
    
    with engine.connect() as conn:
        conn.execute(
            text("""
                INSERT INTO cart_activity 
                (id, customer_id, store_id, cart_token, last_activity_at, created_at)
                VALUES (gen_random_uuid(), :customer_id, :store_id, :cart_token, :last_activity_at, :created_at)
                ON CONFLICT (customer_id, store_id) DO UPDATE SET
                    last_activity_at = EXCLUDED.last_activity_at,
                    cart_token = EXCLUDED.cart_token
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id),
                "cart_token": cart_token or f"cart_{uuid4().hex[:8]}",
                "last_activity_at": last_activity_at,
                "created_at": last_activity_at
            }
        )
        conn.commit()


# ==================== RECORD_CART_ACTIVITY TESTS ====================

@pytest.mark.asyncio
async def test_record_cart_activity_creates_new(tracker, test_customer_id, test_store_id):
    """Test record_cart_activity creates new record when none exists"""
    result = await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_123")
    
    assert result is True
    
    # Verify record exists in database
    with engine.connect() as conn:
        db_result = conn.execute(
            text("""
                SELECT customer_id, store_id, cart_token, last_activity_at 
                FROM cart_activity 
                WHERE customer_id = :customer_id AND store_id = :store_id
            """),
            {"customer_id": str(test_customer_id), "store_id": str(test_store_id)}
        )
        row = db_result.fetchone()
        assert row is not None
        assert row[2] == "cart_token_123"  # cart_token
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_record_cart_activity_updates_existing(tracker, test_customer_id, test_store_id):
    """Test record_cart_activity updates existing record"""
    # Create initial record
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_1")
    
    # Get initial timestamp
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT last_activity_at FROM cart_activity WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(test_customer_id), "store_id": str(test_store_id)}
        )
        initial_timestamp = result.fetchone()[0]
    
    # Wait a bit and update
    import asyncio
    await asyncio.sleep(0.1)
    
    result = await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_2")
    assert result is True
    
    # Verify record was updated
    with engine.connect() as conn:
        db_result = conn.execute(
            text("SELECT cart_token, last_activity_at FROM cart_activity WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(test_customer_id), "store_id": str(test_store_id)}
        )
        row = db_result.fetchone()
        assert row[0] == "cart_token_2"  # cart_token updated
        assert row[1] > initial_timestamp  # timestamp updated
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_record_cart_activity_without_cart_token(tracker, test_customer_id, test_store_id):
    """Test record_cart_activity works without cart_token"""
    result = await tracker.record_cart_activity(test_customer_id, test_store_id, None)
    
    assert result is True
    
    # Verify record exists
    with engine.connect() as conn:
        db_result = conn.execute(
            text("SELECT cart_token FROM cart_activity WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(test_customer_id), "store_id": str(test_store_id)}
        )
        row = db_result.fetchone()
        assert row is not None
        assert row[0] is None
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_record_cart_activity_timestamp_updated(tracker, test_customer_id, test_store_id):
    """Test that record_cart_activity updates the timestamp to now"""
    from datetime import timezone
    
    # Create old record
    old_time = datetime.utcnow() - timedelta(hours=1)
    create_activity_record_directly(test_customer_id, test_store_id, old_time)
    
    # Record new activity
    await tracker.record_cart_activity(test_customer_id, test_store_id)
    
    # Verify timestamp was updated
    last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert last_activity is not None
    
    # Should be very recent (within last few seconds)
    # Database returns timezone-aware datetime, so make utcnow timezone-aware too
    now = datetime.utcnow().replace(tzinfo=timezone.utc)
    time_diff = now - last_activity
    assert time_diff.total_seconds() < 5
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


# ==================== IS_CART_INACTIVE_FOR TESTS ====================

@pytest.mark.asyncio
async def test_is_cart_inactive_for_no_record(tracker, test_customer_id, test_store_id):
    """Test is_cart_inactive_for returns True when no record exists"""
    result = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    
    assert result is True  # No activity = inactive


@pytest.mark.asyncio
async def test_is_cart_inactive_for_recent_activity(tracker, test_customer_id, test_store_id):
    """Test is_cart_inactive_for returns False for recent activity"""
    # Create recent activity
    await tracker.record_cart_activity(test_customer_id, test_store_id)
    
    # Check inactivity for 30 minutes
    result = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    
    assert result is False  # Recent activity = not inactive
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_is_cart_inactive_for_old_activity(tracker, test_customer_id, test_store_id):
    """Test is_cart_inactive_for returns True for old activity"""
    # Create old activity (45 minutes ago)
    old_time = datetime.utcnow() - timedelta(minutes=45)
    create_activity_record_directly(test_customer_id, test_store_id, old_time)
    
    # Check inactivity for 30 minutes
    result = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    
    assert result is True  # 45 minutes > 30 minutes = inactive
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_is_cart_inactive_for_boundary(tracker, test_customer_id, test_store_id):
    """Test is_cart_inactive_for at boundary condition"""
    # Create activity exactly at threshold (30 minutes ago)
    threshold_time = datetime.utcnow() - timedelta(minutes=30)
    create_activity_record_directly(test_customer_id, test_store_id, threshold_time)
    
    # Check inactivity for 30 minutes
    result = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    
    # At exact threshold, should be inactive (last_activity < threshold)
    assert result is True
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_is_cart_inactive_for_different_durations(tracker, test_customer_id, test_store_id):
    """Test is_cart_inactive_for with different duration parameters"""
    # Create activity 20 minutes ago
    activity_time = datetime.utcnow() - timedelta(minutes=20)
    create_activity_record_directly(test_customer_id, test_store_id, activity_time)
    
    # Should be inactive for 15 minutes
    result_15 = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=15)
    assert result_15 is True
    
    # Should NOT be inactive for 30 minutes
    result_30 = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    assert result_30 is False
    
    # Should NOT be inactive for 60 minutes
    result_60 = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=60)
    assert result_60 is False
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


# ==================== CLEAR_ACTIVITY TESTS ====================

@pytest.mark.asyncio
async def test_clear_activity_success(tracker, test_customer_id, test_store_id):
    """Test clear_activity removes the activity record"""
    # Create activity
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_123")
    
    # Verify it exists
    last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert last_activity is not None
    
    # Clear activity
    result = await tracker.clear_activity(test_customer_id, test_store_id)
    assert result is True
    
    # Verify it's gone
    last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert last_activity is None
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_clear_activity_no_record(tracker, test_customer_id, test_store_id):
    """Test clear_activity when no record exists"""
    result = await tracker.clear_activity(test_customer_id, test_store_id)
    
    assert result is True  # Should succeed even if no record


@pytest.mark.asyncio
async def test_clear_activity_simulates_checkout(tracker, test_customer_id, test_store_id):
    """Test clear_activity simulates checkout_started or purchase_completed"""
    # Create activity record
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_123")
    
    # Verify activity exists
    is_inactive = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    assert is_inactive is False
    
    # Clear activity (simulating checkout)
    await tracker.clear_activity(test_customer_id, test_store_id)
    
    # After clearing, should be treated as inactive (no record)
    is_inactive = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    assert is_inactive is True


# ==================== GET_LAST_ACTIVITY TESTS ====================

@pytest.mark.asyncio
async def test_get_last_activity_no_record(tracker, test_customer_id, test_store_id):
    """Test get_last_activity returns None when no record exists"""
    result = await tracker.get_last_activity(test_customer_id, test_store_id)
    
    assert result is None


@pytest.mark.asyncio
async def test_get_last_activity_with_record(tracker, test_customer_id, test_store_id):
    """Test get_last_activity returns timestamp when record exists"""
    from datetime import timezone
    
    # Create activity
    await tracker.record_cart_activity(test_customer_id, test_store_id)
    
    result = await tracker.get_last_activity(test_customer_id, test_store_id)
    
    assert result is not None
    assert isinstance(result, datetime)
    
    # Should be very recent
    now = datetime.utcnow().replace(tzinfo=timezone.utc)
    time_diff = now - result
    assert time_diff.total_seconds() < 5
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_last_activity_returns_correct_time(tracker, test_customer_id, test_store_id):
    """Test get_last_activity returns the correct timestamp"""
    from datetime import timezone
    
    # Create activity at specific time
    specific_time = datetime.utcnow() - timedelta(minutes=30)
    create_activity_record_directly(test_customer_id, test_store_id, specific_time)
    
    result = await tracker.get_last_activity(test_customer_id, test_store_id)
    
    assert result is not None
    # Allow small tolerance for database timestamp precision
    # Result is timezone-aware, specific_time was made timezone-aware in create_activity_record_directly
    specific_time_aware = specific_time.replace(tzinfo=timezone.utc)
    time_diff = abs((result - specific_time_aware).total_seconds())
    assert time_diff < 1  # Within 1 second
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


# ==================== GET_INACTIVE_CARTS TESTS ====================

@pytest.mark.asyncio
async def test_get_inactive_carts_empty(tracker, test_store_id):
    """Test get_inactive_carts returns empty list when no inactive carts"""
    result = await tracker.get_inactive_carts(test_store_id, minutes=30)
    
    assert isinstance(result, list)
    assert len(result) == 0


@pytest.mark.asyncio
async def test_get_inactive_carts_with_inactive(tracker, test_customer_id, test_store_id):
    """Test get_inactive_carts returns inactive carts"""
    # Create old activity (inactive)
    old_time = datetime.utcnow() - timedelta(minutes=45)
    cart_token = f"cart_{uuid4().hex[:8]}"
    create_activity_record_directly(test_customer_id, test_store_id, old_time, cart_token)
    
    # Get inactive carts (30 minutes threshold)
    result = await tracker.get_inactive_carts(test_store_id, minutes=30)
    
    assert len(result) >= 1
    
    # Find our test customer in results
    test_customer_record = None
    for record in result:
        if record["customer_id"] == str(test_customer_id):
            test_customer_record = record
            break
    
    assert test_customer_record is not None
    assert test_customer_record["cart_token"] == cart_token
    assert "last_activity_at" in test_customer_record
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_inactive_carts_excludes_active(tracker, test_customer_id, test_store_id):
    """Test get_inactive_carts excludes active carts"""
    # Create recent activity (active)
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_123")
    
    # Get inactive carts (30 minutes threshold)
    result = await tracker.get_inactive_carts(test_store_id, minutes=30)
    
    # Should not include our active cart
    test_customer_record = None
    for record in result:
        if record["customer_id"] == str(test_customer_id):
            test_customer_record = record
            break
    
    assert test_customer_record is None
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_inactive_carts_with_limit(tracker, test_store_id):
    """Test get_inactive_carts respects limit parameter"""
    # Create multiple customers with inactive carts
    customer_ids = []
    for i in range(5):
        customer_id = uuid4()
        customer_ids.append(customer_id)
        
        # Create customer
        with engine.connect() as conn:
            conn.execute(
                text("""
                    INSERT INTO customers (id, store_id, email, first_name, last_name, created_at, updated_at)
                    VALUES (:id, :store_id, :email, 'Test', 'Customer', NOW(), NOW())
                    ON CONFLICT (id) DO NOTHING
                """),
                {
                    "id": str(customer_id),
                    "store_id": str(test_store_id),
                    "email": f"test_{customer_id.hex[:8]}@example.com"
                }
            )
            conn.commit()
        
        # Create inactive cart
        old_time = datetime.utcnow() - timedelta(minutes=45)
        create_activity_record_directly(customer_id, test_store_id, old_time)
    
    try:
        # Get inactive carts with limit
        result = await tracker.get_inactive_carts(test_store_id, minutes=30, limit=3)
        
        # Should respect limit (might be more if other test data exists)
        assert len(result) <= 3
        
    finally:
        # Cleanup
        for customer_id in customer_ids:
            await cleanup_cart_activity(customer_id, test_store_id)
            with engine.connect() as conn:
                conn.execute(
                    text("DELETE FROM customers WHERE id = :id"),
                    {"id": str(customer_id)}
                )
                conn.commit()


@pytest.mark.asyncio
async def test_get_inactive_carts_sorted_by_activity(tracker, test_store_id):
    """Test get_inactive_carts returns results sorted by last_activity_at ASC"""
    # Create multiple customers with different activity times
    customer_ids = []
    base_time = datetime.utcnow() - timedelta(hours=2)
    
    for i in range(3):
        customer_id = uuid4()
        customer_ids.append(customer_id)
        
        # Create customer
        with engine.connect() as conn:
            conn.execute(
                text("""
                    INSERT INTO customers (id, store_id, email, first_name, last_name, created_at, updated_at)
                    VALUES (:id, :store_id, :email, 'Test', 'Customer', NOW(), NOW())
                    ON CONFLICT (id) DO NOTHING
                """),
                {
                    "id": str(customer_id),
                    "store_id": str(test_store_id),
                    "email": f"test_{customer_id.hex[:8]}@example.com"
                }
            )
            conn.commit()
        
        # Create inactive cart with different times (oldest first)
        activity_time = base_time + timedelta(minutes=i * 10)
        create_activity_record_directly(customer_id, test_store_id, activity_time)
    
    try:
        # Get inactive carts
        result = await tracker.get_inactive_carts(test_store_id, minutes=30, limit=10)
        
        # Verify results are sorted by last_activity_at ASC (oldest first)
        if len(result) >= 2:
            for i in range(len(result) - 1):
                assert result[i]["last_activity_at"] <= result[i + 1]["last_activity_at"]
        
    finally:
        # Cleanup
        for customer_id in customer_ids:
            await cleanup_cart_activity(customer_id, test_store_id)
            with engine.connect() as conn:
                conn.execute(
                    text("DELETE FROM customers WHERE id = :id"),
                    {"id": str(customer_id)}
                )
                conn.commit()


# ==================== INTEGRATION TESTS ====================

@pytest.mark.asyncio
async def test_full_cart_activity_lifecycle(tracker, test_customer_id, test_store_id):
    """Test the complete cart activity lifecycle"""
    # Step 1: No activity initially - should be inactive
    is_inactive = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    assert is_inactive is True
    
    last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert last_activity is None
    
    # Step 2: Record activity
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_1")
    
    # Step 3: Should be active now
    is_inactive = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    assert is_inactive is False
    
    last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert last_activity is not None
    
    # Step 4: Update activity (new cart token)
    import asyncio
    await asyncio.sleep(0.1)
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_2")
    
    new_last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert new_last_activity > last_activity
    
    # Step 5: Clear activity (simulating checkout)
    await tracker.clear_activity(test_customer_id, test_store_id)
    
    # Step 6: Should be inactive again
    is_inactive = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=30)
    assert is_inactive is True
    
    last_activity = await tracker.get_last_activity(test_customer_id, test_store_id)
    assert last_activity is None
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_multiple_customers_isolated_activity(tracker, test_store_id):
    """Test that different customers have isolated activity tracking"""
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
        # Record activity for customer 1
        await tracker.record_cart_activity(customer1_id, test_store_id, "cart_1")
        
        # Record old activity for customer 2
        old_time = datetime.utcnow() - timedelta(minutes=45)
        create_activity_record_directly(customer2_id, test_store_id, old_time, "cart_2")
        
        # Customer 1 should be active
        is_inactive_1 = await tracker.is_cart_inactive_for(customer1_id, test_store_id, minutes=30)
        assert is_inactive_1 is False
        
        # Customer 2 should be inactive
        is_inactive_2 = await tracker.is_cart_inactive_for(customer2_id, test_store_id, minutes=30)
        assert is_inactive_2 is True
        
        # Clear customer 1's activity
        await tracker.clear_activity(customer1_id, test_store_id)
        
        # Customer 1 should now be inactive
        is_inactive_1 = await tracker.is_cart_inactive_for(customer1_id, test_store_id, minutes=30)
        assert is_inactive_1 is True
        
        # Customer 2 should still be inactive
        is_inactive_2 = await tracker.is_cart_inactive_for(customer2_id, test_store_id, minutes=30)
        assert is_inactive_2 is True
        
    finally:
        # Cleanup
        await cleanup_cart_activity(customer1_id, test_store_id)
        await cleanup_cart_activity(customer2_id, test_store_id)
        with engine.connect() as conn:
            conn.execute(
                text("DELETE FROM customers WHERE id IN (:id1, :id2)"),
                {"id1": str(customer1_id), "id2": str(customer2_id)}
            )
            conn.commit()


@pytest.mark.asyncio
async def test_cart_abandonment_workflow(tracker, test_customer_id, test_store_id):
    """Test the cart abandonment detection workflow"""
    # Simulate: Customer adds to cart
    await tracker.record_cart_activity(test_customer_id, test_store_id, "cart_token_123")
    
    # Immediately check - should not be abandoned
    is_abandoned = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=60)
    assert is_abandoned is False
    
    # Simulate: Time passes (customer inactive for 60+ minutes)
    old_time = datetime.utcnow() - timedelta(minutes=65)
    create_activity_record_directly(test_customer_id, test_store_id, old_time, "cart_token_123")
    
    # Now should be abandoned
    is_abandoned = await tracker.is_cart_inactive_for(test_customer_id, test_store_id, minutes=60)
    assert is_abandoned is True
    
    # Should appear in inactive carts list
    inactive_carts = await tracker.get_inactive_carts(test_store_id, minutes=60)
    test_cart = None
    for cart in inactive_carts:
        if cart["customer_id"] == str(test_customer_id):
            test_cart = cart
            break
    
    assert test_cart is not None
    assert test_cart["cart_token"] == "cart_token_123"
    
    # Simulate: Customer returns and checks out
    await tracker.clear_activity(test_customer_id, test_store_id)
    
    # Should no longer be in inactive carts
    inactive_carts = await tracker.get_inactive_carts(test_store_id, minutes=60)
    test_cart = None
    for cart in inactive_carts:
        if cart["customer_id"] == str(test_customer_id):
            test_cart = cart
            break
    
    assert test_cart is None
    
    # Cleanup
    await cleanup_cart_activity(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_singleton_instance():
    """Test that singleton instance is properly initialized"""
    from app.services.cart_activity_tracker import cart_activity_tracker
    
    assert cart_activity_tracker is not None
    assert isinstance(cart_activity_tracker, CartActivityTracker)


# ==================== MAIN EXECUTION ====================

if __name__ == "__main__":
    """Run all tests"""
    pytest.main([__file__, "-v", "--tb=short"])
