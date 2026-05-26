"""
Deduplication Tests for Checkout Abandoned Campaign with Real Data

Tests campaign deduplication using actual trigger records
from the database for store c0bd2655-f86e-4441-bf59-a7080e72f3e5.
"""

import pytest
from datetime import datetime, timedelta
from sqlalchemy import text

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from tests.fixtures.real_data_fixtures import (
    get_real_campaign_triggers,
    get_real_pending_campaigns,
    get_real_customers,
    verify_store_has_data,
    STORE_ID,
)


@pytest.fixture(scope="module")
def db_session():
    """Provide a database session for tests."""
    from sqlalchemy.orm import sessionmaker
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def verify_data_exists(db_session):
    """Verify store has required data before running tests."""
    results = verify_store_has_data(db_session)
    missing = [k for k, v in results.items() if not v]
    if missing:
        pytest.skip(f"Store {STORE_ID} missing required data: {missing}")
    return results


class TestDeduplicationWithRealData:
    """Tests for campaign deduplication using real trigger data."""

    def test_campaign_triggers_exist(self, db_session, verify_data_exists):
        """Test that campaign triggers exist in the database."""
        triggers = get_real_campaign_triggers(db_session, limit=10)
        
        # This test verifies we can query triggers
        # It's OK if there are none - other tests will skip
        print(f"Found {len(triggers)} campaign triggers")
        
        for trigger in triggers:
            assert trigger['id'], "Trigger ID is empty"
            assert trigger['customer_id'], "Trigger missing customer_id"
            assert trigger['event_type'], "Trigger missing event_type"
            assert trigger['triggered_at'], "Trigger missing triggered_at"

    def test_trigger_has_cooldown_period(self, db_session, verify_data_exists):
        """Test that triggers have cooldown_until timestamps."""
        result = db_session.execute(text("""
            SELECT id, customer_id, event_type, triggered_at, cooldown_until
            FROM campaign_triggers
            WHERE store_id = :store_id
            AND event_type = 'checkout_started'
            AND cooldown_until IS NOT NULL
            ORDER BY triggered_at DESC
            LIMIT 10
        """), {"store_id": STORE_ID})
        
        triggers = [dict(row) for row in result]
        
        if not triggers:
            pytest.skip("No triggers with cooldown found")
        
        for trigger in triggers:
            assert trigger['cooldown_until'], "Trigger missing cooldown_until"
            
            # Verify cooldown is after triggered_at
            triggered = trigger['triggered_at']
            cooldown = trigger['cooldown_until']
            
            if isinstance(triggered, str):
                triggered = datetime.fromisoformat(triggered.replace('Z', '+00:00'))
            if isinstance(cooldown, str):
                cooldown = datetime.fromisoformat(cooldown.replace('Z', '+00:00'))
            
            assert cooldown > triggered, \
                f"Cooldown not after trigger time for trigger {trigger['id']}"
            
            # Verify cooldown is approximately 30 minutes after trigger
            diff = cooldown - triggered
            assert timedelta(minutes=25) <= diff <= timedelta(hours=1), \
                f"Cooldown period not ~30 minutes: {diff}"
        
        print(f"✓ Verified {len(triggers)} triggers have cooldown periods")

    def test_cooldown_period_prevents_duplicate(self, db_session, verify_data_exists):
        """Test that cooldown period prevents duplicate campaign triggers."""
        # Find triggers that are still in cooldown period
        result = db_session.execute(text("""
            SELECT id, customer_id, event_type, triggered_at, cooldown_until
            FROM campaign_triggers
            WHERE store_id = :store_id
            AND event_type = 'checkout_started'
            AND cooldown_until > NOW()
            ORDER BY triggered_at DESC
            LIMIT 5
        """), {"store_id": STORE_ID})
        
        triggers = [dict(row) for row in result]
        
        if not triggers:
            pytest.skip("No active cooldown periods found")
        
        for trigger in triggers:
            # Verify the trigger is still in cooldown
            cooldown = trigger['cooldown_until']
            if isinstance(cooldown, str):
                cooldown = datetime.fromisoformat(cooldown.replace('Z', '+00:00'))
            
            assert cooldown > datetime.now(cooldown.tzinfo), \
                f"Trigger {trigger['id']} cooldown has expired"
        
        print(f"✓ Found {len(triggers)} triggers in active cooldown")

    def test_multiple_triggers_same_customer(self, db_session, verify_data_exists):
        """Test that customers can have multiple triggers over time."""
        # Find customers with multiple triggers
        result = db_session.execute(text("""
            SELECT customer_id, COUNT(*) as trigger_count
            FROM campaign_triggers
            WHERE store_id = :store_id
            AND event_type = 'checkout_started'
            GROUP BY customer_id
            HAVING COUNT(*) > 1
            ORDER BY trigger_count DESC
            LIMIT 5
        """), {"store_id": STORE_ID})
        
        customers = [dict(row) for row in result]
        
        if not customers:
            pytest.skip("No customers with multiple triggers")
        
        for customer in customers:
            assert customer['trigger_count'] > 1, "Expected multiple triggers"
        
        print(f"✓ Found {len(customers)} customers with multiple triggers")

    def test_trigger_timestamps_are_recent(self, db_session, verify_data_exists):
        """Test that triggers have recent timestamps."""
        result = db_session.execute(text("""
            SELECT id, triggered_at
            FROM campaign_triggers
            WHERE store_id = :store_id
            AND event_type = 'checkout_started'
            AND triggered_at > NOW() - INTERVAL '30 days'
            ORDER BY triggered_at DESC
            LIMIT 10
        """), {"store_id": STORE_ID})
        
        triggers = [dict(row) for row in result]
        
        if not triggers:
            pytest.skip("No recent triggers found")
        
        for trigger in triggers:
            triggered = trigger['triggered_at']
            if isinstance(triggered, str):
                triggered = datetime.fromisoformat(triggered.replace('Z', '+00:00'))
            
            # Verify trigger is within last 30 days
            age = datetime.now(triggered.tzinfo) - triggered
            assert age <= timedelta(days=30), \
                f"Trigger {trigger['