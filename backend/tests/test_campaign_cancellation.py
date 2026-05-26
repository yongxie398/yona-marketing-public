"""
Campaign Cancellation Tests

Tests the campaign superseding logic when customers progress through the purchase funnel.
"""

import pytest
import asyncio
from uuid import uuid4, UUID
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List

# Import services
from app.services.database_service import DatabaseService, db_service
from app.services.customer_state_machine import CustomerStateManager, CustomerJourneyState
from app.services.campaign_scheduler import CampaignScheduler, campaign_scheduler
from app.services.campaign_supersede_service import CampaignSupersedeService, campaign_supersede_service
from app.services.event_processor import EventProcessor


# ==================== TEST FIXTURES ====================

@pytest.fixture(scope="function")
def test_store(db) -> Dict[str, Any]:
    """Create a test store in the database"""
    from sqlalchemy import text
    from app.db import engine
    
    store_id = uuid4()
    store_name = f"Test Store {store_id.hex[:8]}"
    
    with engine.connect() as conn:
        # Insert test store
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
        
        # If store already exists, just return the ID
        if result.rowcount == 0:
            result = conn.execute(
                text("SELECT id FROM stores WHERE name = :name"),
                {"name": store_name}
            )
            store_id = UUID(result.fetchone()[0])
    
    yield {"id": store_id, "name": store_name}
    
    # Cleanup: Delete test store and related data
    with engine.connect() as conn:
        conn.execute(
            text("DELETE FROM campaign_execution WHERE store_id = :store_id"),
            {"store_id": str(store_id)}
        )
        conn.execute(
            text("DELETE FROM customer_journey_state WHERE store_id = :store_id"),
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
def test_customer(db, test_store) -> Dict[str, Any]:
    """Create a test customer in the database"""
    from sqlalchemy import text
    from app.db import engine
    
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
def test_customer_id(test_customer) -> UUID:
    """Get test customer ID from fixture"""
    return test_customer["id"]


@pytest.fixture
def test_store_id(test_store) -> UUID:
    """Get test store ID from fixture"""
    return test_store["id"]


@pytest.fixture
def db() -> DatabaseService:
    """Database service fixture"""
    return db_service


@pytest.fixture
def state_manager(db) -> CustomerStateManager:
    """State manager fixture"""
    return CustomerStateManager(db)


@pytest.fixture
def campaign_supersede() -> CampaignSupersedeService:
    """Campaign supersede service fixture"""
    return campaign_supersede_service


# ==================== HELPER FUNCTIONS ====================

def create_test_event(event_type: str, customer_id: UUID, store_id: UUID, payload: Dict = None) -> Dict[str, Any]:
    """Create a test event"""
    return {
        "id": str(uuid4()),
        "event_type": event_type,
        "customer_id": str(customer_id),
        "store_id": str(store_id),
        "payload": payload or {},
        "occurred_at": datetime.now(timezone.utc).isoformat()
    }


def create_cart_payload(cart_value: float = 50.0) -> Dict:
    """Create a cart event payload"""
    return {
        "total_price": str(cart_value),
        "line_items": [
            {"name": "Test Product", "price": str(cart_value), "quantity": 1}
        ],
        "cart_token": f"cart_{uuid4().hex[:8]}"
    }


def create_checkout_payload(cart_value: float = 50.0) -> Dict:
    """Create a checkout event payload"""
    return {
        "total_price": str(cart_value),
        "line_items": [
            {"name": "Test Product", "price": str(cart_value), "quantity": 1}
        ],
        "cart_token": f"cart_{uuid4().hex[:8]}",
        "checkout_id": f"checkout_{uuid4().hex[:8]}"
    }


def create_product_view_payload(product_name: str = "Test Product") -> Dict:
    """Create a product view event payload"""
    return {
        "product": {
            "name": product_name,
            "product_type": "test",
            "tags": ["test", "product"]
        }
    }


def create_purchase_payload(order_value: float = 50.0) -> Dict:
    """Create a purchase event payload"""
    return {
        "order": {
            "id": f"order_{uuid4().hex[:8]}",
            "name": f"#{uuid4().hex[:6]}",
            "total_price": str(order_value),
            "line_items": [
                {"name": "Test Product", "price": str(order_value), "quantity": 1}
            ]
        }
    }


async def get_pending_campaigns(db: DatabaseService, customer_id: UUID, store_id: UUID) -> List[Dict]:
    """Get pending campaigns for a customer"""
    from sqlalchemy import text
    from app.db import engine
    
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT id, campaign_type, status, scheduled_at, error_message
                FROM campaign_execution
                WHERE customer_id = :customer_id
                  AND store_id = :store_id
                  AND status = 'pending'
                ORDER BY scheduled_at
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id)
            }
        )
        rows = result.fetchall()
        return [
            {
                "id": row[0],
                "campaign_type": row[1],
                "status": row[2],
                "scheduled_at": row[3],
                "error_message": row[4]
            }
            for row in rows
        ]


async def get_all_campaigns(db: DatabaseService, customer_id: UUID, store_id: UUID) -> List[Dict]:
    """Get all campaigns for a customer"""
    from sqlalchemy import text
    from app.db import engine
    
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT id, campaign_type, status, scheduled_at, error_message, created_at
                FROM campaign_execution
                WHERE customer_id = :customer_id
                  AND store_id = :store_id
                ORDER BY created_at
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id)
            }
        )
        rows = result.fetchall()
        return [
            {
                "id": row[0],
                "campaign_type": row[1],
                "status": row[2],
                "scheduled_at": row[3],
                "error_message": row[4],
                "created_at": row[5]
            }
            for row in rows
        ]


async def count_campaigns_by_status(db: DatabaseService, customer_id: UUID, store_id: UUID) -> Dict[str, Dict[str, int]]:
    """Count campaigns by type and status"""
    from sqlalchemy import text
    from app.db import engine
    
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT campaign_type, status, COUNT(*) as count
                FROM campaign_execution
                WHERE customer_id = :customer_id
                  AND store_id = :store_id
                GROUP BY campaign_type, status
            """),
            {
                "customer_id": str(customer_id),
                "store_id": str(store_id)
            }
        )
        rows = result.fetchall()
        counts = {}
        for row in rows:
            campaign_type, status, count = row
            if campaign_type not in counts:
                counts[campaign_type] = {}
            counts[campaign_type][status] = count
        return counts


# ==================== TEST SCENARIOS ====================

@pytest.mark.asyncio
async def test_cart_abandonment_cancelled_on_checkout(db, state_manager, test_customer_id, test_store_id):
    """
    Test 1: Cart abandonment → Checkout
    
    Verify that when a customer adds to cart then enters checkout:
    1. cart_abandonment is scheduled
    2. cart_abandonment is cancelled when checkout_started
    3. checkout_abandonment is scheduled
    """
    print(f"\n🧪 Test 1: Cart → Checkout Cancellation")
    print(f"   Customer: {test_customer_id}")
    print(f"   Store: {test_store_id}")
    
    # Step 1: Process add_to_cart event
    print("   Step 1: Processing add_to_cart event...")
    cart_event = create_test_event(
        "add_to_cart", 
        test_customer_id, 
        test_store_id,
        create_cart_payload(cart_value=50.0)
    )
    
    # Simulate state transition
    transition = await state_manager.process_event_transition(
        str(test_customer_id),
        str(test_store_id),
        "add_to_cart",
        cart_event["payload"]
    )
    
    # Manually schedule cart_abandonment campaign (simulating decision engine)
    from app.services.decision_persistence import DecisionPersistence
    persistence = DecisionPersistence(db)
    
    cart_decision = {
        "decision_type": "send",
        "campaign_type": "cart_abandonment",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(hours=1),
        "decision_reason": "Cart abandonment campaign"
    }
    
    # Create a context and schedule the campaign
    context = {
        "customer": {"id": str(test_customer_id)},
        "store": {"id": str(test_store_id)},
        "trigger_event": cart_event
    }
    
    # Schedule cart abandonment
    scheduled_cart = await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=1),
        decision=cart_decision
    )
    
    # Verify cart_abandonment is pending
    pending = await get_pending_campaigns(db, test_customer_id, test_store_id)
    assert len(pending) == 1, f"Expected 1 pending campaign, got {len(pending)}"
    assert pending[0]["campaign_type"] == "cart_abandonment", f"Expected cart_abandonment, got {pending[0]['campaign_type']}"
    print(f"   ✅ cart_abandonment scheduled (ID: {pending[0]['id']})")
    
    # Step 2: Process checkout_started event
    print("   Step 2: Processing checkout_started event...")
    checkout_event = create_test_event(
        "checkout_started",
        test_customer_id,
        test_store_id,
        create_checkout_payload(cart_value=50.0)
    )
    
    # Process state transition
    transition = await state_manager.process_event_transition(
        str(test_customer_id),
        str(test_store_id),
        "checkout_started",
        checkout_event["payload"]
    )
    
    # Campaign cancellation is now handled by event processor, not state machine
    # For tests, we need to call superseding explicitly
    await campaign_supersede_service.handle_event_superseding(
        event_type="checkout_started",
        customer_id=test_customer_id,
        store_id=test_store_id
    )
    
    # Verify state transitioned to CHECKOUT_ACTIVE
    current_state = await state_manager.get_current_state(str(test_customer_id), str(test_store_id))
    assert current_state["current_state"] == "checkout_active", f"Expected checkout_active, got {current_state['current_state']}"
    print(f"   ✅ State transitioned to CHECKOUT_ACTIVE")
    
    # Step 3: Verify cart_abandonment is cancelled
    print("   Step 3: Verifying cart_abandonment is cancelled...")
    all_campaigns = await get_all_campaigns(db, test_customer_id, test_store_id)
    cart_campaigns = [c for c in all_campaigns if c["campaign_type"] == "cart_abandonment"]
    
    assert len(cart_campaigns) == 1, f"Expected 1 cart_abandonment campaign, got {len(cart_campaigns)}"
    assert cart_campaigns[0]["status"] == "cancelled", f"Expected cancelled, got {cart_campaigns[0]['status']}"
    assert "Superseded by checkout_started event" in cart_campaigns[0]["error_message"], \
        f"Expected superseded message, got {cart_campaigns[0]['error_message']}"
    print(f"   ✅ cart_abandonment cancelled (Reason: {cart_campaigns[0]['error_message']})")
    
    # Step 4: Schedule checkout_abandonment
    print("   Step 4: Scheduling checkout_abandonment...")
    checkout_decision = {
        "decision_type": "send",
        "campaign_type": "checkout_abandonment",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(hours=1),
        "decision_reason": "Checkout abandonment campaign"
    }
    
    scheduled_checkout = await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=1),
        decision=checkout_decision
    )
    
    # Verify checkout_abandonment is pending
    pending = await get_pending_campaigns(db, test_customer_id, test_store_id)
    checkout_campaigns = [c for c in pending if c["campaign_type"] == "checkout_abandonment"]
    
    assert len(checkout_campaigns) == 1, f"Expected 1 checkout_abandonment, got {len(checkout_campaigns)}"
    assert checkout_campaigns[0]["status"] == "pending", f"Expected pending, got {checkout_campaigns[0]['status']}"
    print(f"   ✅ checkout_abandonment scheduled (ID: {checkout_campaigns[0]['id']})")
    
    print("\n✅ Test 1 PASSED: Cart abandonment correctly cancelled on checkout")


@pytest.mark.asyncio
async def test_browse_abandonment_cancelled_on_add_to_cart(db, state_manager, test_customer_id, test_store_id):
    """
    Test 2: Browse abandonment → Add to Cart
    
    Verify that when a customer views a product then adds to cart:
    1. browse_abandonment is scheduled
    2. browse_abandonment is cancelled when add_to_cart
    3. cart_abandonment is scheduled
    """
    print(f"\n🧪 Test 2: Browse → Cart Cancellation")
    
    # Step 1: Process product_view event
    print("   Step 1: Processing product_view event...")
    view_event = create_test_event(
        "product_view",
        test_customer_id,
        test_store_id,
        create_product_view_payload()
    )
    
    await state_manager.process_event_transition(
        str(test_customer_id),
        str(test_store_id),
        "product_view",
        view_event["payload"]
    )
    
    # Schedule browse_abandonment
    browse_decision = {
        "decision_type": "send",
        "campaign_type": "browse_abandonment",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(hours=4),
        "decision_reason": "Browse abandonment campaign"
    }
    
    await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=4),
        decision=browse_decision
    )
    
    pending = await get_pending_campaigns(db, test_customer_id, test_store_id)
    assert len(pending) == 1
    assert pending[0]["campaign_type"] == "browse_abandonment"
    print(f"   ✅ browse_abandonment scheduled")
    
    # Step 2: Process add_to_cart event
    print("   Step 2: Processing add_to_cart event...")
    cart_event = create_test_event(
        "add_to_cart",
        test_customer_id,
        test_store_id,
        create_cart_payload()
    )
    
    await state_manager.process_event_transition(
        str(test_customer_id),
        str(test_store_id),
        "add_to_cart",
        cart_event["payload"]
    )
    
    # Campaign cancellation is now handled by event processor, not state machine
    # For tests, we need to call superseding explicitly
    await campaign_supersede_service.handle_event_superseding(
        event_type="add_to_cart",
        customer_id=test_customer_id,
        store_id=test_store_id
    )
    
    # Step 3: Verify browse_abandonment is cancelled
    print("   Step 3: Verifying browse_abandonment is cancelled...")
    all_campaigns = await get_all_campaigns(db, test_customer_id, test_store_id)
    browse_campaigns = [c for c in all_campaigns if c["campaign_type"] == "browse_abandonment"]
    
    assert len(browse_campaigns) == 1
    assert browse_campaigns[0]["status"] == "cancelled"
    print(f"   ✅ browse_abandonment cancelled")
    
    # Step 4: Schedule cart_abandonment
    print("   Step 4: Scheduling cart_abandonment...")
    cart_decision = {
        "decision_type": "send",
        "campaign_type": "cart_abandonment",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(hours=1),
        "decision_reason": "Cart abandonment campaign"
    }
    
    await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=1),
        decision=cart_decision
    )
    
    pending = await get_pending_campaigns(db, test_customer_id, test_store_id)
    cart_campaigns = [c for c in pending if c["campaign_type"] == "cart_abandonment"]
    assert len(cart_campaigns) == 1
    print(f"   ✅ cart_abandonment scheduled")
    
    print("\n✅ Test 2 PASSED: Browse abandonment correctly cancelled on add to cart")


@pytest.mark.asyncio
async def test_all_abandonment_cancelled_on_purchase(db, state_manager, test_customer_id, test_store_id):
    """
    Test 3: Multiple Abandonment → Purchase
    
    Verify that when a customer has multiple pending abandonment campaigns and completes purchase:
    1. All abandonment campaigns are cancelled
    2. post_purchase campaign is scheduled
    """
    print(f"\n🧪 Test 3: All Abandonment → Purchase Cancellation")
    
    # Step 1: Schedule multiple abandonment campaigns
    print("   Step 1: Scheduling multiple abandonment campaigns...")
    
    campaigns = [
        ("browse_abandonment", timedelta(hours=4)),
        ("cart_abandonment", timedelta(hours=1)),
        ("checkout_abandonment", timedelta(hours=1)),
    ]
    
    for campaign_type, delay in campaigns:
        decision = {
            "decision_type": "send",
            "campaign_type": campaign_type,
            "channel": "email",
            "scheduled_at": datetime.now(timezone.utc) + delay,
            "decision_reason": f"{campaign_type} campaign"
        }
        
        await db.schedule_campaign(
            customer_id=str(test_customer_id),
            store_id=str(test_store_id),
            scheduled_time=datetime.now(timezone.utc) + delay,
            decision=decision
        )
        print(f"   ✅ {campaign_type} scheduled")
    
    # Verify all 3 are pending
    pending = await get_pending_campaigns(db, test_customer_id, test_store_id)
    assert len(pending) == 3, f"Expected 3 pending campaigns, got {len(pending)}"
    
    # Step 2: Process purchase_completed event
    print("   Step 2: Processing purchase_completed event...")
    
    # First transition to checkout_active
    await state_manager.process_event_transition(
        str(test_customer_id),
        str(test_store_id),
        "checkout_started",
        create_checkout_payload()
    )
    
    # Then transition to purchased
    purchase_event = create_test_event(
        "purchase_completed",
        test_customer_id,
        test_store_id,
        create_purchase_payload()
    )
    
    await state_manager.process_event_transition(
        str(test_customer_id),
        str(test_store_id),
        "purchase_completed",
        purchase_event["payload"]
    )
    
    # Campaign cancellation is now handled by event processor, not state machine
    # For tests, we need to call superseding explicitly for both checkout and purchase
    await campaign_supersede_service.handle_event_superseding(
        event_type="checkout_started",
        customer_id=test_customer_id,
        store_id=test_store_id
    )
    await campaign_supersede_service.handle_event_superseding(
        event_type="purchase_completed",
        customer_id=test_customer_id,
        store_id=test_store_id
    )
    
    # Step 3: Verify all abandonment campaigns are cancelled
    print("   Step 3: Verifying all abandonment campaigns are cancelled...")
    counts = await count_campaigns_by_status(db, test_customer_id, test_store_id)
    
    abandonment_types = ["cart_abandonment", "checkout_abandonment", "browse_abandonment"]
    for campaign_type in abandonment_types:
        assert campaign_type in counts, f"Missing {campaign_type} in counts"
        assert "cancelled" in counts[campaign_type], f"{campaign_type} not cancelled"
        assert counts[campaign_type]["cancelled"] == 1, f"Expected 1 cancelled {campaign_type}"
        print(f"   ✅ {campaign_type} cancelled")
    
    # Step 4: Schedule post_purchase
    print("   Step 4: Scheduling post_purchase campaign...")
    post_purchase_decision = {
        "decision_type": "send",
        "campaign_type": "post_purchase",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(days=7),
        "decision_reason": "Post-purchase follow-up"
    }
    
    await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(days=7),
        decision=post_purchase_decision
    )
    
    pending = await get_pending_campaigns(db, test_customer_id, test_store_id)
    post_purchase = [c for c in pending if c["campaign_type"] == "post_purchase"]
    assert len(post_purchase) == 1
    print(f"   ✅ post_purchase scheduled")
    
    print("\n✅ Test 3 PASSED: All abandonment campaigns correctly cancelled on purchase")


@pytest.mark.asyncio
async def test_checkout_abandonment_higher_priority_than_cart(db, state_manager, test_customer_id, test_store_id):
    """
    Test 4: Campaign Priority Order
    
    Verify that checkout_abandonment has higher priority than cart_abandonment
    when in CHECKOUT_ACTIVE state.
    """
    print(f"\n🧪 Test 4: Campaign Priority Order")
    
    # Get eligibility for CHECKOUT_ACTIVE state
    eligibility = await state_manager.get_campaign_eligibility(str(test_customer_id), str(test_store_id))
    
    # Manually set state to CHECKOUT_ACTIVE for testing
    await state_manager.db.update_customer_journey_state({
        "customer_id": str(test_customer_id),
        "store_id": str(test_store_id),
        "current_state": "checkout_active",
        "previous_state": "cart_active",
        "transition_reason": "checkout_started",
        "entered_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    })
    
    # Get eligibility for CHECKOUT_ACTIVE
    eligibility = await state_manager.get_campaign_eligibility(str(test_customer_id), str(test_store_id))
    
    print(f"   Current State: {eligibility['current_state']}")
    print(f"   Eligible: {eligibility['eligible_campaigns']}")
    print(f"   Ineligible: {eligibility['ineligible_campaigns']}")
    
    # Verify checkout_abandonment is eligible
    assert "checkout_abandonment" in eligibility["eligible_campaigns"], \
        "checkout_abandonment should be eligible in CHECKOUT_ACTIVE"
    
    # Verify cart_abandonment is NOT eligible
    assert "cart_abandonment" in eligibility["ineligible_campaigns"], \
        "cart_abandonment should be ineligible in CHECKOUT_ACTIVE"
    
    print(f"   ✅ checkout_abandonment eligible, cart_abandonment ineligible in CHECKOUT_ACTIVE")
    print("\n✅ Test 4 PASSED: Correct campaign priority in CHECKOUT_ACTIVE state")


@pytest.mark.asyncio
async def test_scheduler_ignores_cancelled_campaigns(db, test_customer_id, test_store_id):
    """
    Test 5: Scheduler Behavior
    
    Verify that the scheduler query only returns pending campaigns, not cancelled ones.
    """
    print(f"\n🧪 Test 5: Scheduler Ignores Cancelled Campaigns")
    
    # Schedule and then cancel a campaign
    decision = {
        "decision_type": "send",
        "campaign_type": "cart_abandonment",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(hours=1),
        "decision_reason": "Test campaign"
    }
    
    scheduled = await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=1),
        decision=decision
    )
    
    # Cancel the campaign
    cancelled_count = await db.cancel_pending_campaigns(
        customer_id=test_customer_id,
        store_id=test_store_id,
        campaign_types=["cart_abandonment"],
        reason="Test cancellation"
    )
    
    assert cancelled_count == 1, f"Expected 1 cancelled, got {cancelled_count}"
    print(f"   ✅ Campaign cancelled")
    
    # Verify scheduler query doesn't return cancelled campaigns
    from sqlalchemy import text
    from app.db import engine
    
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT COUNT(*) 
                FROM campaign_execution 
                WHERE customer_id = :customer_id
                  AND store_id = :store_id
                  AND status = 'pending'
                  AND scheduled_at <= NOW()
            """),
            {
                "customer_id": str(test_customer_id),
                "store_id": str(test_store_id)
            }
        )
        count = result.scalar_one()
        assert count == 0, f"Expected 0 pending campaigns, got {count}"
    
    print(f"   ✅ Scheduler query returns 0 cancelled campaigns")
    print("\n✅ Test 5 PASSED: Scheduler correctly ignores cancelled campaigns")


@pytest.mark.asyncio
async def test_no_error_when_no_campaigns_to_cancel(db, state_manager, test_customer_id, test_store_id):
    """
    Test 6.1: Edge Case - No Pending Campaigns
    
    Verify that no error occurs when trying to cancel campaigns that don't exist.
    """
    print(f"\n🧪 Test 6.1: No Error When No Campaigns to Cancel")
    
    # Try to cancel campaigns when none exist
    cancelled_count = await db.cancel_pending_campaigns(
        customer_id=test_customer_id,
        store_id=test_store_id,
        campaign_types=["cart_abandonment", "browse_abandonment"],
        reason="Test cancellation with no campaigns"
    )
    
    assert cancelled_count == 0, f"Expected 0 cancelled, got {cancelled_count}"
    print(f"   ✅ No error, returned 0 cancelled campaigns")
    print("\n✅ Test 6.1 PASSED: No error when no campaigns to cancel")


@pytest.mark.asyncio
async def test_duplicate_cancellation_handled_gracefully(db, state_manager, test_customer_id, test_store_id):
    """
    Test 6.2: Edge Case - Duplicate Cancellation
    
    Verify that attempting to cancel already cancelled campaigns is handled gracefully.
    """
    print(f"\n🧪 Test 6.2: Duplicate Cancellation Handled Gracefully")
    
    # Schedule a campaign
    decision = {
        "decision_type": "send",
        "campaign_type": "cart_abandonment",
        "channel": "email",
        "scheduled_at": datetime.now(timezone.utc) + timedelta(hours=1),
        "decision_reason": "Test campaign"
    }
    
    await db.schedule_campaign(
        customer_id=str(test_customer_id),
        store_id=str(test_store_id),
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=1),
        decision=decision
    )
    
    # Cancel it once
    cancelled_count_1 = await db.cancel_pending_campaigns(
        customer_id=test_customer_id,
        store_id=test_store_id,
        campaign_types=["cart_abandonment"],
        reason="First cancellation"
    )
    assert cancelled_count_1 == 1, f"Expected 1 cancelled on first attempt, got {cancelled_count_1}"
    print(f"   ✅ First cancellation: {cancelled_count_1} campaigns")
    
    # Try to cancel again
    cancelled_count_2 = await db.cancel_pending_campaigns(
        customer_id=test_customer_id,
        store_id=test_store_id,
        campaign_types=["cart_abandonment"],
        reason="Second cancellation"
    )
    assert cancelled_count_2 == 0, f"Expected 0 cancelled on second attempt, got {cancelled_count_2}"
    print(f"   ✅ Second cancellation: {cancelled_count_2} campaigns (already cancelled)")
    
    print("\n✅ Test 6.2 PASSED: Duplicate cancellation handled gracefully")


# ==================== MAIN EXECUTION ====================

if __name__ == "__main__":
    """Run all tests"""
    pytest.main([__file__, "-v", "--tb=short"])
