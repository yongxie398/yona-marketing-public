"""
Unit tests for BillingService plan change functionality using local database

Tests the plan upgrade/downgrade logic including:
- Upgrade from Starter to Growth (immediate)
- Downgrade from Growth to Starter (immediate)
- Same plan changes
- Error handling

These tests use the local development database for data,
but mock Shopify API calls to avoid external dependencies.
"""
import pytest
from uuid import uuid4, UUID
from datetime import datetime, timezone, timedelta
from sqlalchemy import text
from unittest.mock import patch, AsyncMock, MagicMock

from app.services.billing_service import BillingService
from app.db import SessionLocal


# Fixture to mock all Shopify API calls
@pytest.fixture(autouse=True)
def mock_shopify_api():
    """Automatically mock all Shopify API calls for all tests"""
    with patch('app.services.shopify_billing_service.ShopifyBillingService._make_graphql_request') as mock_graphql, \
         patch('app.services.shopify_billing_service.ShopifyBillingService.update_app_subscription_plan') as mock_update, \
         patch('app.services.shopify_billing_service.ShopifyBillingService.cancel_app_subscription') as mock_cancel:
        
        # Default successful response for GraphQL
        mock_graphql.return_value = {
            "data": {
                "node": {
                    "id": "gid://shopify/AppSubscription/12345",
                    "status": "ACTIVE"
                }
            }
        }
        
        # Mock update_app_subscription_plan
        mock_update.return_value = {
            'success': True,
            'confirmation_url': 'https://admin.shopify.com/confirm/change',
            'subscription_id': 'gid://shopify/AppSubscription/12345'
        }
        
        # Mock cancel_app_subscription
        mock_cancel.return_value = {
            'success': True,
            'confirmation_url': 'https://admin.shopify.com/confirm/cancel',
            'message': 'Cancellation approved'
        }
        
        yield {"graphql": mock_graphql, "update": mock_update, "cancel": mock_cancel}


@pytest.fixture
def db():
    """Provide database session for tests"""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def create_store(db):
    """Create a test store"""
    store_id = str(uuid4())
    db.execute(text("""
        INSERT INTO stores (id, domain, access_token, created_at)
        VALUES (:id, :domain, :token, NOW())
    """), {
        'id': store_id,
        'domain': f'test-store-{store_id[:8]}.myshopify.com',
        'token': 'test_token'
    })
    db.commit()
    return store_id


@pytest.fixture
def create_plans(db):
    """Create test plans with unique slugs"""
    import uuid
    unique_suffix = str(uuid.uuid4())[:8]
    starter_id = str(uuid4())
    growth_id = str(uuid4())
    
    # Use unique slugs to avoid conflicts with existing plans
    starter_slug = f'starter_test_{unique_suffix}'
    growth_slug = f'growth_test_{unique_suffix}'
    
    db.execute(text("""
        INSERT INTO plans (id, name, slug, price_monthly, revenue_share_percentage, first_month_free, created_at, updated_at)
        VALUES (:id, 'Starter Test', :slug, 0.00, 2.5, true, NOW(), NOW())
    """), {'id': starter_id, 'slug': starter_slug})
    
    db.execute(text("""
        INSERT INTO plans (id, name, slug, price_monthly, revenue_share_percentage, first_month_free, created_at, updated_at)
        VALUES (:id, 'Growth Test', :slug, 29.00, 1.5, false, NOW(), NOW())
    """), {'id': growth_id, 'slug': growth_slug})
    
    db.commit()
    return {'starter': starter_id, 'growth': growth_id, 'starter_slug': starter_slug, 'growth_slug': growth_slug}


@pytest.fixture
def create_subscription(db, create_store, create_plans):
    """Create a test subscription"""
    def _create_subscription(plan_type='starter', status='active'):
        subscription_id = str(uuid4())
        plan_id = create_plans[plan_type]
        store_id = create_store
        
        db.execute(text("""
            INSERT INTO subscriptions (
                id, store_id, plan_id, status, 
                shopify_subscription_id, current_period_start, current_period_end,
                created_at, updated_at
            )
            VALUES (
                :id, :store_id, :plan_id, :status,
                :shopify_id, NOW(), NOW() + INTERVAL '30 days',
                NOW(), NOW()
            )
        """), {
            'id': subscription_id,
            'store_id': store_id,
            'plan_id': plan_id,
            'status': status,
            'shopify_id': f'sub_{plan_type}_{subscription_id[:8]}'
        })
        db.commit()
        return subscription_id, store_id, plan_id
    
    return _create_subscription


class TestBillingServicePlanChangesDB:
    """Test cases for BillingService plan change functionality using database"""
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_upgrade_starter_to_growth(self, db, create_subscription, create_plans):
        """Test PU-001: Upgrade from $0 to $29 plan returns immediate action"""
        # Arrange
        subscription_id, store_id, starter_plan_id = create_subscription('starter')
        growth_plan_id = create_plans['growth']
        
        # Mock Shopify API call
        with patch('app.services.billing_service.ShopifyBillingService.update_app_subscription_plan') as mock_update:
            mock_update.return_value = {
                'success': True,
                'confirmation_url': 'https://admin.shopify.com/confirm/upgrade',
                'subscription_id': 'new_sub_id'
            }
            
            # Act
            result = await BillingService.update_subscription_plan(
                store_id=UUID(store_id),
                new_plan_id=UUID(growth_plan_id),
                return_url="https://test-store.myshopify.com/admin/apps/yona-marketing/billing"
            )
        
        # Assert
        assert result['action'] in ['immediate', 'confirmation_required']
        assert result['is_upgrade'] is True
        assert 'Growth' in result['message'] or 'growth' in result['message'].lower()
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_downgrade_growth_to_starter(self, db, create_subscription, create_plans):
        """Test PU-002: Downgrade from $29 to $0 plan returns immediate action"""
        # Arrange
        subscription_id, store_id, growth_plan_id = create_subscription('growth')
        starter_plan_id = create_plans['starter']
        
        # Mock Shopify API call
        with patch('app.services.billing_service.ShopifyBillingService.update_app_subscription_plan') as mock_update:
            mock_update.return_value = {
                'success': True,
                'confirmation_url': 'https://admin.shopify.com/confirm/downgrade',
                'subscription_id': 'existing_sub_id'
            }
            
            # Act
            result = await BillingService.update_subscription_plan(
                store_id=UUID(store_id),
                new_plan_id=UUID(starter_plan_id)
            )
        
        # Assert
        assert result['action'] == 'immediate'
        assert result['is_downgrade'] is True
        assert 'scheduled_date' not in result
        assert 'Starter' in result['message'] or 'starter' in result['message'].lower()
        
        db_result = db.execute(text("""
            SELECT scheduled_plan_id, scheduled_change_date
            FROM subscriptions 
            WHERE id = :id
        """), {'id': subscription_id}).fetchone()
        
        assert db_result is not None
        assert db_result[0] is None
        assert db_result[1] is None
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_same_plan(self, db, create_subscription, create_plans):
        """Test PU-003: Attempt to change to same plan returns none action"""
        # Arrange
        subscription_id, store_id, starter_plan_id = create_subscription('starter')
        
        # Act - Try to "upgrade" to same plan
        result = await BillingService.update_subscription_plan(
            store_id=UUID(store_id),
            new_plan_id=UUID(starter_plan_id)
        )
        
        # Assert
        assert result['action'] == 'none'
        assert 'Already on this plan' in result['message']
    
    @pytest.mark.asyncio
    async def test_update_subscription_plan_no_subscription(self, db, create_store):
        """Test PU-004: No active subscription returns error"""
        # Arrange - Store exists but no subscription
        store_id = create_store
        random_plan_id = str(uuid4())
        import uuid
        unique_suffix = str(uuid.uuid4())[:8]
        
        # Create a plan so the query doesn't fail on plan lookup (use unique slug)
        db.execute(text("""
            INSERT INTO plans (id, name, slug, price_monthly, revenue_share_percentage, first_month_free, created_at, updated_at)
            VALUES (:id, 'Test', :slug, 29.00, 1.5, false, NOW(), NOW())
        """), {'id': random_plan_id, 'slug': f'test_{unique_suffix}'})
        db.commit()
        
        # Act
        result = await BillingService.update_subscription_plan(
            store_id=UUID(store_id),
            new_plan_id=UUID(random_plan_id)
        )
        
        # Assert
        assert result['action'] == 'error'
        assert 'No active subscription found' in result['message']
    
    @pytest.mark.asyncio
    async def test_cancel_scheduled_plan_change_success(self, db, create_subscription, create_plans):
        """Test PU-006: Cancel pending downgrade success"""
        # Arrange
        subscription_id, store_id, growth_plan_id = create_subscription('growth')
        starter_plan_id = create_plans['starter']
        
        # Set up scheduled change
        db.execute(text("""
            UPDATE subscriptions 
            SET scheduled_plan_id = :plan_id,
                scheduled_change_date = NOW() + INTERVAL '15 days'
            WHERE id = :id
        """), {'id': subscription_id, 'plan_id': starter_plan_id})
        db.commit()
        
        # Mock Shopify API call
        with patch('app.services.billing_service.ShopifyBillingService.cancel_app_subscription') as mock_cancel:
            mock_cancel.return_value = {
                'success': True,
                'message': 'Cancellation approved'
            }
            
            # Act
            result = await BillingService.cancel_scheduled_plan_change(UUID(store_id))
        
        # Assert
        assert result['success'] is True
        assert 'cancellation' in result['message'].lower() or 'approve' in result['message'].lower()
        
        # Verify pending_cancellation flag is set
        db_result = db.execute(text("""
            SELECT pending_cancellation, scheduled_plan_id
            FROM subscriptions 
            WHERE id = :id
        """), {'id': subscription_id}).fetchone()
        
        assert db_result is not None
        assert db_result[0] is True  # pending_cancellation
        assert str(db_result[1]) == starter_plan_id  # scheduled_plan_id still set
    
    @pytest.mark.asyncio
    async def test_cancel_scheduled_plan_change_none_pending(self, db, create_subscription):
        """Test PU-007: Cancel when no pending change returns error"""
        # Arrange
        subscription_id, store_id, _ = create_subscription('growth')
        
        # Act
        result = await BillingService.cancel_scheduled_plan_change(UUID(store_id))
        
        # Assert
        assert result['success'] is False
        assert 'No scheduled plan change to cancel' in result['message']
    
    @pytest.mark.asyncio
    async def test_get_pending_plan_change_exists(self, db, create_subscription, create_plans):
        """Test PU-008: Get pending change info returns details"""
        # Arrange
        subscription_id, store_id, growth_plan_id = create_subscription('growth')
        starter_plan_id = create_plans['starter']
        
        # Set up scheduled change
        db.execute(text("""
            UPDATE subscriptions 
            SET scheduled_plan_id = :plan_id,
                scheduled_change_date = NOW() + INTERVAL '15 days'
            WHERE id = :id
        """), {'id': subscription_id, 'plan_id': starter_plan_id})
        db.commit()
        
        # Act
        result = await BillingService.get_pending_plan_change(UUID(store_id))
        
        # Assert
        assert result is not None
        assert result['type'] == 'downgrade'
        assert 'Starter' in result['to_plan_name'] or 'starter' in result['to_plan_name'].lower()
        assert result['days_remaining'] >= 0
        assert result['can_cancel'] is True
        assert 'effective_date' in result
    
    @pytest.mark.asyncio
    async def test_get_pending_plan_change_none(self, db, create_subscription):
        """Test PU-009: No pending change returns None"""
        # Arrange
        subscription_id, store_id, _ = create_subscription('growth')
        
        # Act
        result = await BillingService.get_pending_plan_change(UUID(store_id))
        
        # Assert
        assert result is None
