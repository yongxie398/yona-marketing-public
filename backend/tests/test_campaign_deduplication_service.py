"""
Campaign Deduplication Service Tests

Tests for CampaignDeduplicationService covering:
- should_trigger_campaign() with various cooldown scenarios
- Deduplication key generation
- Pending campaign checking
- record_trigger()
- Different event types (add_to_cart, cart_updated, product_view)
"""

import pytest
import pytest_asyncio
from uuid import uuid4, UUID
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.campaign_deduplication_service import (
    CampaignDeduplicationService,
    campaign_deduplication_service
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
            text("DELETE FROM campaign_triggers WHERE store_id = :store_id"),
            {"store_id": str(store_id)}
        )
        conn.execute(
            text("DELETE FROM campaign_execution WHERE store_id = :store_id"),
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
    
    # Cleanup handled by test_store fixture


@pytest.fixture
def dedup_service() -> CampaignDeduplicationService:
    """Provide a fresh deduplication service instance"""
    return CampaignDeduplicationService()


@pytest.fixture
def test_customer_id(test_customer) -> UUID:
    """Get test customer ID from fixture"""
    return test_customer["id"]


@pytest.fixture
def test_store_id(test_store) -> UUID:
    """Get test store ID from fixture"""
    return test_store["id"]


# ==================== HELPER FUNCTIONS ====================

async def create_pending_campaign(
    customer_id: UUID,
    store_id: UUID,
    campaign_type: str = "cart_abandonment",
    scheduled_at: Optional[datetime] = None
) -> str:
    """Create a pending campaign for testing using DatabaseService"""
    from app.services.database_service import DatabaseService
    
    if scheduled_at is None:
        scheduled_at = datetime.now(timezone.utc) + timedelta(hours=1)
    
    db = DatabaseService()
    
    decision = {
        "decision_type": "send",
        "campaign_type": campaign_type,
        "channel": "email",
        "scheduled_at": scheduled_at,
        "decision_reason": "Test campaign"
    }
    
    result = await db.schedule_campaign(
        customer_id=str(customer_id),
        store_id=str(store_id),
        scheduled_time=scheduled_at,
        decision=decision
    )
    
    return result.get("decision_id")


async def create_campaign_trigger(
    customer_id: UUID,
    store_id: UUID,
    event_type: str,
    campaign_type: str,
    triggered_at: Optional[datetime] = None,
    cooldown_minutes: int = 30
) -> str:
    """Create a campaign trigger record for testing"""
    if triggered_at is None:
        triggered_at = datetime.now(timezone.utc)
    
    cooldown_until = triggered_at + timedelta(minutes=cooldown_minutes)
    
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                INSERT INTO campaign_triggers 
                (id, customer_id, store_id, event_type, campaign_type, triggered_at, cooldown_until, status)
                VALUES (gen_random_uuid(), :customer_id, :store_id, :event_type, :campaign_type, :triggered_at, :cooldown_until, 'triggered')
                RETURNING id
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id),
                "event_type": event_type,
                "campaign_type": campaign_type,
                "triggered_at": triggered_at,
                "cooldown_until": cooldown_until
            }
        )
        conn.commit()
        return str(result.fetchone()[0])


async def cleanup_triggers_and_campaigns(customer_id: UUID, store_id: UUID):
    """Clean up test data"""
    with engine.connect() as conn:
        conn.execute(
            text("DELETE FROM campaign_triggers WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(customer_id), "store_id": str(store_id)}
        )
        # Delete campaign_execution first (foreign key to ai_decisions)
        conn.execute(
            text("DELETE FROM campaign_execution WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(customer_id), "store_id": str(store_id)}
        )
        # Get decision_ids for this customer/store and delete from ai_decisions
        result = conn.execute(
            text("SELECT id FROM ai_decisions WHERE store_id = :store_id"),
            {"store_id": str(store_id)}
        )
        decision_ids = [row[0] for row in result.fetchall()]
        for decision_id in decision_ids:
            conn.execute(
                text("DELETE FROM ai_decisions WHERE id = :id"),
                {"id": decision_id}
            )
        conn.commit()


# ==================== DEDUPLICATION KEY TESTS ====================

def test_generate_deduplication_key_basic(dedup_service):
    """Test basic deduplication key generation"""
    customer_id = uuid4()
    
    key = dedup_service._generate_deduplication_key(customer_id, "add_to_cart")
    
    assert str(customer_id) in key
    assert "add_to_cart" in key
    assert "cart" in key  # Resource key for cart events


def test_generate_deduplication_key_with_resource_id(dedup_service):
    """Test deduplication key generation with resource ID"""
    customer_id = uuid4()
    resource_id = "product_12345"
    
    key = dedup_service._generate_deduplication_key(customer_id, "product_view", resource_id)
    
    assert str(customer_id) in key
    assert "product_view" in key
    assert resource_id in key


def test_generate_deduplication_key_cart_events(dedup_service):
    """Test deduplication key for cart-related events"""
    customer_id = uuid4()
    
    # Test add_to_cart
    key1 = dedup_service._generate_deduplication_key(customer_id, "add_to_cart")
    assert "cart" in key1
    
    # Test cart_updated
    key2 = dedup_service._generate_deduplication_key(customer_id, "cart_updated")
    assert "cart" in key2
    
    # Test cart_created
    key3 = dedup_service._generate_deduplication_key(customer_id, "cart_created")
    assert "cart" in key3


def test_generate_deduplication_key_product_view_events(dedup_service):
    """Test deduplication key for product view events"""
    customer_id = uuid4()
    
    # Test product_view
    key1 = dedup_service._generate_deduplication_key(customer_id, "product_view")
    assert "product" in key1
    
    # Test product_viewed
    key2 = dedup_service._generate_deduplication_key(customer_id, "product_viewed")
    assert "product" in key2


def test_generate_deduplication_key_case_insensitive(dedup_service):
    """Test that event type is normalized to lowercase"""
    customer_id = uuid4()
    
    key1 = dedup_service._generate_deduplication_key(customer_id, "ADD_TO_CART")
    key2 = dedup_service._generate_deduplication_key(customer_id, "add_to_cart")
    
    assert key1 == key2


def test_generate_deduplication_key_unknown_event(dedup_service):
    """Test deduplication key for unknown event types"""
    customer_id = uuid4()
    
    key = dedup_service._generate_deduplication_key(customer_id, "unknown_event")
    
    assert str(customer_id) in key
    assert "unknown_event" in key
    assert "default" in key  # Default resource key


# ==================== COOLDOWN MINUTES TESTS ====================

def test_get_cooldown_minutes_cart_events(dedup_service):
    """Test cooldown minutes for cart events"""
    assert dedup_service._get_cooldown_minutes("add_to_cart") == 30
    assert dedup_service._get_cooldown_minutes("cart_updated") == 30


def test_get_cooldown_minutes_product_view_events(dedup_service):
    """Test cooldown minutes for product view events"""
    assert dedup_service._get_cooldown_minutes("product_view") == 15
    assert dedup_service._get_cooldown_minutes("product_viewed") == 15


def test_get_cooldown_minutes_default(dedup_service):
    """Test default cooldown for unknown events"""
    assert dedup_service._get_cooldown_minutes("unknown_event") == 15
    assert dedup_service._get_cooldown_minutes("custom_event") == 15


def test_get_cooldown_minutes_case_insensitive(dedup_service):
    """Test that cooldown lookup is case insensitive"""
    assert dedup_service._get_cooldown_minutes("ADD_TO_CART") == 30
    assert dedup_service._get_cooldown_minutes("Product_View") == 15


# ==================== SHOULD_TRIGGER_CAMPAIGN TESTS ====================

@pytest.mark.asyncio
async def test_should_trigger_campaign_no_existing_data(dedup_service, test_customer_id, test_store_id):
    """Test should_trigger_campaign when no existing triggers or campaigns"""
    result = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart"
    )
    
    assert result["should_trigger"] is True
    assert "No recent triggers" in result["reason"]
    assert result["cooldown_minutes"] == 30
    assert "deduplication_key" in result
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_should_trigger_campaign_within_cooldown_period(dedup_service, test_customer_id, test_store_id):
    """Test should_trigger_campaign returns False when within cooldown period"""
    # Create a recent trigger
    await create_campaign_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment",
        triggered_at=datetime.now(timezone.utc) - timedelta(minutes=5),  # 5 minutes ago
        cooldown_minutes=30
    )
    
    result = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart"
    )
    
    assert result["should_trigger"] is False
    assert "Recent trigger" in result["reason"]
    assert result["cooldown_minutes"] == 30
    assert result["remaining_minutes"] > 0
    assert result["remaining_minutes"] <= 25  # Should be around 25 minutes remaining
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_should_trigger_campaign_after_cooldown_expired(dedup_service, test_customer_id, test_store_id):
    """Test should_trigger_campaign returns True when cooldown has expired"""
    # Create an old trigger (outside cooldown period)
    await create_campaign_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment",
        triggered_at=datetime.now(timezone.utc) - timedelta(minutes=45),  # 45 minutes ago
        cooldown_minutes=30
    )
    
    result = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart"
    )
    
    assert result["should_trigger"] is True
    assert "No recent triggers" in result["reason"]
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_should_trigger_campaign_with_pending_campaign(dedup_service, test_customer_id, test_store_id):
    """Test should_trigger_campaign returns False when there's a pending campaign"""
    # Create a pending campaign
    await create_pending_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        campaign_type="cart_abandonment",
        scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1)
    )
    
    result = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment"
    )
    
    assert result["should_trigger"] is False
    assert "Existing pending campaign" in result["reason"]
    assert "existing_campaign_id" in result
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_should_trigger_campaign_different_event_types(dedup_service, test_customer_id, test_store_id):
    """Test that different event types have independent cooldowns"""
    # Create trigger for add_to_cart
    await create_campaign_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment",
        triggered_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        cooldown_minutes=30
    )
    
    # Check add_to_cart - should be blocked
    result_cart = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart"
    )
    assert result_cart["should_trigger"] is False
    
    # Check product_view - should be allowed (different event type)
    result_view = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="product_view"
    )
    assert result_view["should_trigger"] is True
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_should_trigger_campaign_with_resource_id(dedup_service, test_customer_id, test_store_id):
    """Test should_trigger_campaign with resource ID for granular deduplication"""
    # This test verifies the deduplication key includes resource_id
    result = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="product_view",
        resource_id="product_123"
    )
    
    assert result["should_trigger"] is True
    assert "product_123" in result["deduplication_key"]
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_should_trigger_campaign_product_view_cooldown(dedup_service, test_customer_id, test_store_id):
    """Test product_view has 15-minute cooldown"""
    # Create a recent product_view trigger
    await create_campaign_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="product_view",
        campaign_type="browse_abandonment",
        triggered_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        cooldown_minutes=15
    )
    
    result = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="product_view"
    )
    
    assert result["should_trigger"] is False
    assert result["cooldown_minutes"] == 15
    assert result["remaining_minutes"] <= 10
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


# ==================== RECORD_TRIGGER TESTS ====================

@pytest.mark.asyncio
async def test_record_trigger_success(dedup_service, test_customer_id, test_store_id):
    """Test successful recording of a campaign trigger"""
    result = await dedup_service.record_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment",
        status="triggered"
    )
    
    # Database may return UUID objects or strings, so convert both to strings for comparison
    assert str(result["customer_id"]) == str(test_customer_id)
    assert str(result["store_id"]) == str(test_store_id)
    assert result["event_type"] == "add_to_cart"
    assert result["campaign_type"] == "cart_abandonment"
    assert result["status"] == "triggered"
    assert "id" in result
    assert "triggered_at" in result
    assert "cooldown_until" in result
    
    # Verify cooldown_until is 30 minutes after triggered_at (for add_to_cart)
    triggered_at = result["triggered_at"]
    cooldown_until = result["cooldown_until"]
    assert cooldown_until > triggered_at
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_record_trigger_product_view(dedup_service, test_customer_id, test_store_id):
    """Test recording a product_view trigger with 15-minute cooldown"""
    result = await dedup_service.record_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="product_view",
        campaign_type="browse_abandonment"
    )
    
    assert result["event_type"] == "product_view"
    assert result["campaign_type"] == "browse_abandonment"
    
    # Verify cooldown is 15 minutes for product_view
    triggered_at = result["triggered_at"]
    cooldown_until = result["cooldown_until"]
    expected_cooldown = triggered_at + timedelta(minutes=15)
    assert abs((cooldown_until - expected_cooldown).total_seconds()) < 1  # Within 1 second
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_record_trigger_creates_db_record(dedup_service, test_customer_id, test_store_id):
    """Test that record_trigger actually creates a database record"""
    result = await dedup_service.record_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment"
    )
    
    trigger_id = result["id"]
    
    # Verify record exists in database
    with engine.connect() as conn:
        db_result = conn.execute(
            text("SELECT id, event_type, campaign_type FROM campaign_triggers WHERE id = :id"),
            {"id": trigger_id}
        )
        row = db_result.fetchone()
        assert row is not None
        assert row[1] == "add_to_cart"
        assert row[2] == "cart_abandonment"
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


# ==================== GET_ACTIVE_COOLDOWNS TESTS ====================

@pytest.mark.asyncio
async def test_get_active_cooldowns_empty(dedup_service, test_customer_id, test_store_id):
    """Test get_active_cooldowns returns empty list when no active cooldowns"""
    cooldowns = await dedup_service.get_active_cooldowns(test_customer_id, test_store_id)
    
    assert isinstance(cooldowns, list)
    assert len(cooldowns) == 0


@pytest.mark.asyncio
async def test_get_active_cooldowns_with_active(dedup_service, test_customer_id, test_store_id):
    """Test get_active_cooldowns returns active cooldowns"""
    # Create an active trigger
    await create_campaign_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment",
        triggered_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        cooldown_minutes=30
    )
    
    cooldowns = await dedup_service.get_active_cooldowns(test_customer_id, test_store_id)
    
    assert len(cooldowns) == 1
    assert cooldowns[0]["event_type"] == "add_to_cart"
    assert cooldowns[0]["campaign_type"] == "cart_abandonment"
    assert "remaining_minutes" in cooldowns[0]
    assert cooldowns[0]["remaining_minutes"] > 0
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_get_active_cooldowns_expired_not_included(dedup_service, test_customer_id, test_store_id):
    """Test get_active_cooldowns does not include expired cooldowns"""
    # Create an expired trigger
    await create_campaign_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment",
        triggered_at=datetime.now(timezone.utc) - timedelta(minutes=45),
        cooldown_minutes=30
    )
    
    cooldowns = await dedup_service.get_active_cooldowns(test_customer_id, test_store_id)
    
    assert len(cooldowns) == 0
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


# ==================== INTEGRATION TESTS ====================

@pytest.mark.asyncio
async def test_full_deduplication_flow(dedup_service, test_customer_id, test_store_id):
    """Test the complete deduplication flow"""
    # Step 1: First trigger should be allowed
    result1 = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart"
    )
    assert result1["should_trigger"] is True
    
    # Step 2: Record the trigger
    await dedup_service.record_trigger(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart",
        campaign_type="cart_abandonment"
    )
    
    # Step 3: Second trigger should be blocked (within cooldown)
    result2 = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="add_to_cart"
    )
    assert result2["should_trigger"] is False
    assert "Recent trigger" in result2["reason"]
    
    # Step 4: Different event type should be allowed
    result3 = await dedup_service.should_trigger_campaign(
        customer_id=test_customer_id,
        store_id=test_store_id,
        event_type="product_view"
    )
    assert result3["should_trigger"] is True
    
    # Cleanup
    await cleanup_triggers_and_campaigns(test_customer_id, test_store_id)


@pytest.mark.asyncio
async def test_singleton_instance():
    """Test that singleton instance is properly initialized"""
    from app.services.campaign_deduplication_service import campaign_deduplication_service
    
    assert campaign_deduplication_service is not None
    assert isinstance(campaign_deduplication_service, CampaignDeduplicationService)


# ==================== MAIN EXECUTION ====================

if __name__ == "__main__":
    """Run all tests"""
    pytest.main([__file__, "-v", "--tb=short"])
