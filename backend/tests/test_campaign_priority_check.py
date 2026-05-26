"""
Campaign Priority Check Tests

Tests for _check_higher_priority_pending method in AIDecisionEngine.
Verifies that higher priority pending campaigns block lower priority ones.

Test IDs:
- PRI-001: Higher priority pending blocks lower priority
- PRI-002: Same priority allows creation
- PRI-003: Lower priority does not block higher priority
- PRI-004: No pending campaigns allows creation
- PRI-005: Multiple campaigns with higher priority blocks
- PRI-006: checkout_abandonment blocked by pending post_purchase
- PRI-006b: checkout_abandonment allowed when no higher priority pending
- PRI-007: DB error fails open
- PRI-008: Missing parameters fails open
"""

import pytest
import pytest_asyncio
from uuid import uuid4, UUID
from datetime import datetime, timezone, timedelta
from typing import Optional
from unittest.mock import AsyncMock, patch, MagicMock

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.ai_decision_engine import AIDecisionEngine, CampaignType
from app.db import engine


# ==================== FIXTURES ====================

@pytest.fixture
def decision_engine():
    """Create AIDecisionEngine instance with mocked dependencies"""
    mock_db = AsyncMock()
    mock_ai = AsyncMock()
    return AIDecisionEngine(mock_db, mock_ai)


@pytest.fixture(scope="function")
def test_store():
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
            text("DELETE FROM campaign_execution WHERE store_id = :store_id"),
            {"store_id": str(store_id)}
        )
        conn.execute(
            text("DELETE FROM campaign_triggers WHERE store_id = :store_id"),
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
def test_customer(test_store):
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


# ==================== HELPER FUNCTIONS ====================

async def create_pending_campaign(
    customer_id: UUID,
    store_id: UUID,
    campaign_type: str,
    scheduled_at: Optional[datetime] = None
) -> Optional[str]:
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
    
    return result.get("decision_id") if result else None


async def cleanup_campaigns(customer_id: UUID, store_id: UUID):
    """Clean up test campaigns"""
    with engine.connect() as conn:
        conn.execute(
            text("DELETE FROM campaign_execution WHERE customer_id = :customer_id AND store_id = :store_id"),
            {"customer_id": str(customer_id), "store_id": str(store_id)}
        )
        conn.commit()


# ==================== UNIT TESTS ====================

class TestCheckHigherPriorityPendingUnit:
    """Unit tests for _check_higher_priority_pending with mocked DB"""

    @pytest.mark.asyncio
    async def test_higher_priority_pending_blocks_lower(self, decision_engine):
        """
        Test ID: PRI-001
        Scenario: checkout_abandonment (priority 4) pending, browse_abandonment (priority 2) requested
        Expected: should_create=False
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())
        
        # Mock database to return checkout_abandonment as pending
        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('checkout_abandonment',)]))
        
        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn
            
            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='browse_abandonment'
            )
        
        assert result['should_create'] is False
        assert 'checkout_abandonment' in result['reason']

    @pytest.mark.asyncio
    async def test_same_priority_allowed(self, decision_engine):
        """
        Test ID: PRI-002
        Scenario: cart_abandonment (priority 3) pending, cart_abandonment (priority 3) requested
        Expected: should_create=True
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())
        
        # Mock database to return cart_abandonment as pending
        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('cart_abandonment',)]))
        
        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn
            
            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='cart_abandonment'
            )
        
        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_lower_priority_does_not_block_higher(self, decision_engine):
        """
        Test ID: PRI-003
        Scenario: browse_abandonment (priority 2) pending, checkout_abandonment (priority 4) requested
        Expected: should_create=True
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())
        
        # Mock database to return browse_abandonment as pending
        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('browse_abandonment',)]))
        
        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn
            
            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='checkout_abandonment'
            )
        
        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_no_pending_campaigns_allows_creation(self, decision_engine):
        """
        Test ID: PRI-004
        Scenario: No pending campaigns, browse_abandonment requested
        Expected: should_create=True
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())
        
        # Mock database to return empty result
        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([]))
        
        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn
            
            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='browse_abandonment'
            )
        
        assert result['should_create'] is True
        assert 'No higher priority campaigns pending' in result['reason']

    @pytest.mark.asyncio
    async def test_multiple_campaigns_with_higher_priority_blocks(self, decision_engine):
        """
        Test ID: PRI-005
        Scenario: Multiple pending (browse_abandonment + cart_abandonment), browse_abandonment requested
        Expected: should_create=False (blocked by cart_abandonment)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())
        
        # Mock database to return multiple campaigns
        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([
            ('browse_abandonment',),
            ('cart_abandonment',)  # Higher priority (3 > 2)
        ]))
        
        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn
            
            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='browse_abandonment'
            )
        
        assert result['should_create'] is False
        assert 'cart_abandonment' in result['reason']

    @pytest.mark.asyncio
    async def test_checkout_abandonment_queries_db_for_higher_priority(self, decision_engine):
        """
        Test ID: PRI-006
        Scenario: checkout_abandonment (priority 4) requested, post_purchase (priority 5) pending
        Expected: should_create=False (post_purchase has higher priority)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('post_purchase',)]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='checkout_abandonment'
            )

        assert result['should_create'] is False
        assert 'post_purchase' in result['reason']

    @pytest.mark.asyncio
    async def test_checkout_abandonment_allowed_when_no_higher_priority(self, decision_engine):
        """
        Test ID: PRI-006b
        Scenario: checkout_abandonment (priority 4) requested, only lower priority pending
        Expected: should_create=True
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('cart_abandonment',)]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='checkout_abandonment'
            )

        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_db_error_fails_open(self, decision_engine):
        """
        Test ID: PRI-007
        Scenario: Database query fails
        Expected: should_create=True (fail open)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())
        
        with patch('app.db.engine') as mock_engine:
            mock_engine.connect.side_effect = Exception("DB connection failed")
            
            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='browse_abandonment'
            )
        
        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_missing_parameters_fails_open(self, decision_engine):
        """
        Test ID: PRI-008
        Scenario: Missing customer_id, store_id, or campaign_type
        Expected: should_create=True (fail open)
        """
        # Test missing customer_id
        result = await decision_engine._check_higher_priority_pending(
            customer_id=None,
            store_id=str(uuid4()),
            new_campaign_type='browse_abandonment'
        )
        assert result['should_create'] is True
        
        # Test missing store_id
        result = await decision_engine._check_higher_priority_pending(
            customer_id=str(uuid4()),
            store_id=None,
            new_campaign_type='browse_abandonment'
        )
        assert result['should_create'] is True
        
        # Test missing campaign_type
        result = await decision_engine._check_higher_priority_pending(
            customer_id=str(uuid4()),
            store_id=str(uuid4()),
            new_campaign_type=None
        )
        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_post_purchase_not_blocked_by_browse_abandonment(self, decision_engine):
        """
        Test ID: PRI-009
        Scenario: browse_abandonment (priority 2) pending, post_purchase requested
        Expected: should_create=True (post_purchase has independent lifecycle)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('browse_abandonment',)]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='post_purchase'
            )

        assert result['should_create'] is True
        assert 'independent lifecycle' in result['reason']

    @pytest.mark.asyncio
    async def test_post_purchase_not_blocked_by_cart_abandonment(self, decision_engine):
        """
        Test ID: PRI-010
        Scenario: cart_abandonment (priority 3) pending, post_purchase requested
        Expected: should_create=True (post_purchase has independent lifecycle)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('cart_abandonment',)]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='post_purchase'
            )

        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_post_purchase_not_blocked_by_checkout_abandonment(self, decision_engine):
        """
        Test ID: PRI-011
        Scenario: checkout_abandonment (priority 4) pending, post_purchase requested
        Expected: should_create=True (post_purchase has independent lifecycle)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('checkout_abandonment',)]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='post_purchase'
            )

        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_post_purchase_not_blocked_by_all_abandonment(self, decision_engine):
        """
        Test ID: PRI-012
        Scenario: All abandonment types pending, post_purchase requested
        Expected: should_create=True (post_purchase has independent lifecycle)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([
            ('browse_abandonment',),
            ('cart_abandonment',),
            ('checkout_abandonment',),
        ]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='post_purchase'
            )

        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_re_engagement_not_blocked_by_abandonment(self, decision_engine):
        """
        Test ID: PRI-013
        Scenario: cart_abandonment pending, re_engagement requested
        Expected: should_create=True (re_engagement has independent lifecycle)
        """
        customer_id = str(uuid4())
        store_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([('cart_abandonment',)]))

        with patch('app.db.engine') as mock_engine:
            mock_conn = MagicMock()
            mock_conn.execute.return_value = mock_result
            mock_engine.connect.return_value.__enter__.return_value = mock_conn

            result = await decision_engine._check_higher_priority_pending(
                customer_id=customer_id,
                store_id=store_id,
                new_campaign_type='re_engagement'
            )

        assert result['should_create'] is True


# ==================== INTEGRATION TESTS ====================

@pytest.mark.integration
@pytest.mark.database
class TestCheckHigherPriorityPendingIntegration:
    """Integration tests with real database"""

    @pytest.mark.asyncio
    async def test_checkout_blocks_browse_real_db(self, test_customer, test_store):
        """
        Test ID: PRI-001-INT
        Create checkout_abandonment pending, verify browse_abandonment is blocked
        """
        customer_id = test_customer['id']
        store_id = test_store['id']
        
        try:
            # Step 1: Create checkout_abandonment pending campaign
            decision_id = await create_pending_campaign(
                customer_id=customer_id,
                store_id=store_id,
                campaign_type='checkout_abandonment'
            )
            assert decision_id is not None, "Failed to create pending campaign"
            
            # Step 2: Create decision engine and test
            mock_db = AsyncMock()
            mock_ai = AsyncMock()
            engine = AIDecisionEngine(mock_db, mock_ai)
            
            result = await engine._check_higher_priority_pending(
                customer_id=str(customer_id),
                store_id=str(store_id),
                new_campaign_type='browse_abandonment'
            )
            
            assert result['should_create'] is False
            assert 'checkout_abandonment' in result['reason']
        finally:
            # Cleanup
            await cleanup_campaigns(customer_id, store_id)

    @pytest.mark.asyncio
    async def test_cart_blocks_browse_real_db(self, test_customer, test_store):
        """
        Test ID: PRI-002-INT
        Create cart_abandonment pending, verify browse_abandonment is blocked
        """
        customer_id = test_customer['id']
        store_id = test_store['id']
        
        try:
            # Step 1: Create cart_abandonment pending campaign
            decision_id = await create_pending_campaign(
                customer_id=customer_id,
                store_id=store_id,
                campaign_type='cart_abandonment'
            )
            assert decision_id is not None
            
            # Step 2: Test browse_abandonment is blocked
            mock_db = AsyncMock()
            mock_ai = AsyncMock()
            engine = AIDecisionEngine(mock_db, mock_ai)
            
            result = await engine._check_higher_priority_pending(
                customer_id=str(customer_id),
                store_id=str(store_id),
                new_campaign_type='browse_abandonment'
            )
            
            assert result['should_create'] is False
            assert 'cart_abandonment' in result['reason']
        finally:
            await cleanup_campaigns(customer_id, store_id)

    @pytest.mark.asyncio
    async def test_browse_does_not_block_checkout_real_db(self, test_customer, test_store):
        """
        Test ID: PRI-003-INT
        Create browse_abandonment pending, verify checkout_abandonment is allowed
        """
        customer_id = test_customer['id']
        store_id = test_store['id']
        
        try:
            # Step 1: Create browse_abandonment pending campaign
            decision_id = await create_pending_campaign(
                customer_id=customer_id,
                store_id=store_id,
                campaign_type='browse_abandonment'
            )
            assert decision_id is not None
            
            # Step 2: Test checkout_abandonment is allowed
            mock_db = AsyncMock()
            mock_ai = AsyncMock()
            engine = AIDecisionEngine(mock_db, mock_ai)
            
            result = await engine._check_higher_priority_pending(
                customer_id=str(customer_id),
                store_id=str(store_id),
                new_campaign_type='checkout_abandonment'
            )
            
            assert result['should_create'] is True
        finally:
            await cleanup_campaigns(customer_id, store_id)

    @pytest.mark.asyncio
    async def test_no_pending_allows_creation_real_db(self, test_customer, test_store):
        """
        Test ID: PRI-004-INT
        No pending campaigns, verify any campaign is allowed
        """
        customer_id = test_customer['id']
        store_id = test_store['id']
        
        # Ensure no pending campaigns (cleanup should have run)
        await cleanup_campaigns(customer_id, store_id)
        
        mock_db = AsyncMock()
        mock_ai = AsyncMock()
        engine = AIDecisionEngine(mock_db, mock_ai)
        
        result = await engine._check_higher_priority_pending(
            customer_id=str(customer_id),
            store_id=str(store_id),
            new_campaign_type='browse_abandonment'
        )
        
        assert result['should_create'] is True

    @pytest.mark.asyncio
    async def test_post_purchase_not_blocked_by_browse_real_db(self, test_customer, test_store):
        """
        Test ID: PRI-009-INT
        Create browse_abandonment pending, verify post_purchase is NOT blocked
        """
        customer_id = test_customer['id']
        store_id = test_store['id']

        try:
            decision_id = await create_pending_campaign(
                customer_id=customer_id,
                store_id=store_id,
                campaign_type='browse_abandonment'
            )
            assert decision_id is not None

            mock_db = AsyncMock()
            mock_ai = AsyncMock()
            de = AIDecisionEngine(mock_db, mock_ai)

            result = await de._check_higher_priority_pending(
                customer_id=str(customer_id),
                store_id=str(store_id),
                new_campaign_type='post_purchase'
            )

            assert result['should_create'] is True
            assert 'independent lifecycle' in result['reason']
        finally:
            await cleanup_campaigns(customer_id, store_id)

    @pytest.mark.asyncio
    async def test_post_purchase_blocks_checkout_abandonment_real_db(self, test_customer, test_store):
        """
        Test ID: PRI-014-INT
        Create post_purchase pending, verify checkout_abandonment is blocked
        """
        customer_id = test_customer['id']
        store_id = test_store['id']

        try:
            decision_id = await create_pending_campaign(
                customer_id=customer_id,
                store_id=store_id,
                campaign_type='post_purchase'
            )
            assert decision_id is not None

            mock_db = AsyncMock()
            mock_ai = AsyncMock()
            de = AIDecisionEngine(mock_db, mock_ai)

            result = await de._check_higher_priority_pending(
                customer_id=str(customer_id),
                store_id=str(store_id),
                new_campaign_type='checkout_abandonment'
            )

            assert result['should_create'] is False
            assert 'post_purchase' in result['reason']
        finally:
            await cleanup_campaigns(customer_id, store_id)


# ==================== MAIN EXECUTION ====================

if __name__ == "__main__":
    """Run all tests"""
    pytest.main([__file__, "-v", "--tb=short"])
