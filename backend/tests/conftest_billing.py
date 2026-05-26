"""
Billing-specific test fixtures for Yona Marketing

This module provides billing-specific fixtures for testing:
- Plan fixtures (Starter, Growth)
- Subscription fixtures
- Billing event fixtures
- Store billing quota fixtures
- Store billing summary fixtures
"""

import pytest
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from decimal import Decimal
import json

from sqlalchemy import text


# =============================================================================
# Billing Test Fixtures
# =============================================================================

@pytest.fixture
def starter_plan(db_session) -> Dict[str, Any]:
    """Create a Starter plan fixture"""
    plan_id = uuid4()
    data = {
        'id': str(plan_id),
        'slug': 'starter',
        'name': 'Starter',
        'description': 'Free tier with 2.5% revenue share',
        'price_monthly': 0.00,
        'price_annually': 0.00,
        'revenue_share_percentage': 2.50,
        'features': json.dumps({
            'max_orders': 500,
            'ai_messages': 20,
            'analytics': 'basic',
            'support': 'email'
        }),
        'is_active': True,
        'created_at': datetime.now(timezone.utc),
        'updated_at': datetime.now(timezone.utc),
    }
    
    db_session.execute(text("""
        INSERT INTO plans (
            id, slug, name, description, price_monthly, price_annually,
            revenue_share_percentage, features, is_active, created_at, updated_at
        ) VALUES (
            :id, :slug, :name, :description, :price_monthly, :price_annually,
            :revenue_share_percentage, :features, :is_active, :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def growth_plan(db_session) -> Dict[str, Any]:
    """Create a Growth plan fixture"""
    plan_id = uuid4()
    data = {
        'id': str(plan_id),
        'slug': 'growth',
        'name': 'Growth',
        'description': '$29/month with 1.5% revenue share',
        'price_monthly': 29.00,
        'price_annually': 290.00,
        'revenue_share_percentage': 1.50,
        'features': json.dumps({
            'max_orders': None,
            'ai_messages': 50,
            'analytics': 'advanced',
            'support': 'priority'
        }),
        'is_active': True,
        'created_at': datetime.now(timezone.utc),
        'updated_at': datetime.now(timezone.utc),
    }
    
    db_session.execute(text("""
        INSERT INTO plans (
            id, slug, name, description, price_monthly, price_annually,
            revenue_share_percentage, features, is_active, created_at, updated_at
        ) VALUES (
            :id, :slug, :name, :description, :price_monthly, :price_annually,
            :revenue_share_percentage, :features, :is_active, :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def active_subscription(db_session, test_factory, starter_plan) -> Dict[str, Any]:
    """Create an active subscription fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    plan_id = UUID(starter_plan['id'])
    subscription_id = uuid4()
    
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=30)
    
    data = {
        'id': str(subscription_id),
        'store_id': str(store_id),
        'plan_id': str(plan_id),
        'shopify_subscription_id': f'shopify_sub_{subscription_id}',
        'shopify_recurring_charge_id': f'shopify_charge_{subscription_id}',
        'shopify_line_item_id': f'shopify_line_{subscription_id}',
        'status': 'active',
        'billing_cycle': 'monthly',
        'current_period_start': now,
        'current_period_end': period_end,
        'cancelled_at': None,
        'scheduled_plan_id': None,
        'scheduled_change_date': None,
        'created_at': now,
        'updated_at': now,
    }
    
    db_session.execute(text("""
        INSERT INTO subscriptions (
            id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
            shopify_line_item_id, status, billing_cycle, current_period_start,
            current_period_end, cancelled_at, scheduled_plan_id, scheduled_change_date,
            created_at, updated_at
        ) VALUES (
            :id, :store_id, :plan_id, :shopify_subscription_id, :shopify_recurring_charge_id,
            :shopify_line_item_id, :status, :billing_cycle, :current_period_start,
            :current_period_end, :cancelled_at, :scheduled_plan_id, :scheduled_change_date,
            :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def pending_subscription(db_session, test_factory, starter_plan) -> Dict[str, Any]:
    """Create a pending subscription fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    plan_id = UUID(starter_plan['id'])
    subscription_id = uuid4()
    
    now = datetime.now(timezone.utc)
    
    data = {
        'id': str(subscription_id),
        'store_id': str(store_id),
        'plan_id': str(plan_id),
        'shopify_subscription_id': None,
        'shopify_recurring_charge_id': None,
        'shopify_line_item_id': None,
        'status': 'pending',
        'billing_cycle': 'monthly',
        'current_period_start': None,
        'current_period_end': None,
        'cancelled_at': None,
        'scheduled_plan_id': None,
        'scheduled_change_date': None,
        'created_at': now,
        'updated_at': now,
    }
    
    db_session.execute(text("""
        INSERT INTO subscriptions (
            id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
            shopify_line_item_id, status, billing_cycle, current_period_start,
            current_period_end, cancelled_at, scheduled_plan_id, scheduled_change_date,
            created_at, updated_at
        ) VALUES (
            :id, :store_id, :plan_id, :shopify_subscription_id, :shopify_recurring_charge_id,
            :shopify_line_item_id, :status, :billing_cycle, :current_period_start,
            :current_period_end, :cancelled_at, :scheduled_plan_id, :scheduled_change_date,
            :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def subscription_with_scheduled_change(db_session, test_factory, growth_plan, starter_plan) -> Dict[str, Any]:
    """Create a subscription with a scheduled downgrade"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    growth_plan_id = UUID(growth_plan['id'])
    starter_plan_id = UUID(starter_plan['id'])
    subscription_id = uuid4()
    
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=15)
    
    data = {
        'id': str(subscription_id),
        'store_id': str(store_id),
        'plan_id': str(growth_plan_id),
        'shopify_subscription_id': f'shopify_sub_{subscription_id}',
        'shopify_recurring_charge_id': f'shopify_charge_{subscription_id}',
        'shopify_line_item_id': f'shopify_line_{subscription_id}',
        'status': 'active',
        'billing_cycle': 'monthly',
        'current_period_start': now - timedelta(days=15),
        'current_period_end': period_end,
        'cancelled_at': None,
        'scheduled_plan_id': str(starter_plan_id),
        'scheduled_change_date': period_end,
        'created_at': now - timedelta(days=15),
        'updated_at': now,
    }
    
    db_session.execute(text("""
        INSERT INTO subscriptions (
            id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
            shopify_line_item_id, status, billing_cycle, current_period_start,
            current_period_end, cancelled_at, scheduled_plan_id, scheduled_change_date,
            created_at, updated_at
        ) VALUES (
            :id, :store_id, :plan_id, :shopify_subscription_id, :shopify_recurring_charge_id,
            :shopify_line_item_id, :status, :billing_cycle, :current_period_start,
            :current_period_end, :cancelled_at, :scheduled_plan_id, :scheduled_change_date,
            :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def store_billing_quota(db_session, test_factory) -> Dict[str, Any]:
    """Create a store billing quota fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    quota_id = uuid4()
    
    now = datetime.now(timezone.utc)
    
    data = {
        'id': str(quota_id),
        'store_id': str(store_id),
        'max_monthly_ai_spend': 100.00,
        'current_monthly_spent': 25.50,
        'current_monthly_recovered': 500.00,
        'reset_date': now - timedelta(days=5),
        'is_active': True,
        'created_at': now,
        'updated_at': now,
    }
    
    db_session.execute(text("""
        INSERT INTO store_billing_quotas (
            id, store_id, max_monthly_ai_spend, current_monthly_spent,
            current_monthly_recovered, reset_date, is_active, created_at, updated_at
        ) VALUES (
            :id, :store_id, :max_monthly_ai_spend, :current_monthly_spent,
            :current_monthly_recovered, :reset_date, :is_active, :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def store_billing_summary(db_session, test_factory, starter_plan) -> Dict[str, Any]:
    """Create a store billing summary fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    plan_id = UUID(starter_plan['id'])
    summary_id = uuid4()
    
    now = datetime.now(timezone.utc)
    current_month = now.strftime("%Y-%m")
    
    data = {
        'id': str(summary_id),
        'store_id': str(store_id),
        'month_year': current_month,
        'plan_id': str(plan_id),
        'base_fee_paid': 0.00,
        'usage_fees_paid': 45.00,
        'total_revenue_recovered': 562.50,
        'total_revenue_share': 45.00,
        'ai_messages_sent': 15,
        'ai_cost_incurred': 12.50,
        'is_active': True,
        'closed_at': None,
        'created_at': now,
        'updated_at': now,
    }
    
    db_session.execute(text("""
        INSERT INTO store_billing_summaries (
            id, store_id, month_year, plan_id, base_fee_paid, usage_fees_paid,
            total_revenue_recovered, total_revenue_share, ai_messages_sent,
            ai_cost_incurred, is_active, closed_at, created_at, updated_at
        ) VALUES (
            :id, :store_id, :month_year, :plan_id, :base_fee_paid, :usage_fees_paid,
            :total_revenue_recovered, :total_revenue_share, :ai_messages_sent,
            :ai_cost_incurred, :is_active, :closed_at, :created_at, :updated_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def pending_billing_event(db_session, test_factory) -> Dict[str, Any]:
    """Create a pending billing event fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    event_id = uuid4()
    order_id = uuid4()
    message_id = uuid4()
    
    now = datetime.now(timezone.utc)
    
    data = {
        'id': str(event_id),
        'tenant_id': str(uuid4()),
        'store_id': str(store_id),
        'order_id': str(order_id),
        'message_id': str(message_id),
        'revenue_amount': 125.00,
        'fee_percentage': 2.50,
        'calculated_fee': 3.13,
        'plan_type': 'starter',
        'attribution_window_days': 7,
        'billing_status': 'pending',
        'billed_at': None,
        'retry_count': 0,
        'last_retry_at': None,
        'shopify_usage_charge_id': None,
        'created_at': now,
    }
    
    db_session.execute(text("""
        INSERT INTO billing_events (
            id, tenant_id, store_id, order_id, message_id, revenue_amount,
            fee_percentage, calculated_fee, plan_type, attribution_window_days,
            billing_status, billed_at, retry_count, last_retry_at,
            shopify_usage_charge_id, created_at
        ) VALUES (
            :id, :tenant_id, :store_id, :order_id, :message_id, :revenue_amount,
            :fee_percentage, :calculated_fee, :plan_type, :attribution_window_days,
            :billing_status, :billed_at, :retry_count, :last_retry_at,
            :shopify_usage_charge_id, :created_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def failed_billing_event(db_session, test_factory) -> Dict[str, Any]:
    """Create a failed billing event fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    event_id = uuid4()
    order_id = uuid4()
    message_id = uuid4()
    
    now = datetime.now(timezone.utc)
    
    data = {
        'id': str(event_id),
        'tenant_id': str(uuid4()),
        'store_id': str(store_id),
        'order_id': str(order_id),
        'message_id': str(message_id),
        'revenue_amount': 250.00,
        'fee_percentage': 2.50,
        'calculated_fee': 6.25,
        'plan_type': 'starter',
        'attribution_window_days': 7,
        'billing_status': 'failed',
        'billed_at': None,
        'retry_count': 2,
        'last_retry_at': now - timedelta(hours=2),
        'shopify_usage_charge_id': None,
        'created_at': now - timedelta(days=1),
    }
    
    db_session.execute(text("""
        INSERT INTO billing_events (
            id, tenant_id, store_id, order_id, message_id, revenue_amount,
            fee_percentage, calculated_fee, plan_type, attribution_window_days,
            billing_status, billed_at, retry_count, last_retry_at,
            shopify_usage_charge_id, created_at
        ) VALUES (
            :id, :tenant_id, :store_id, :order_id, :message_id, :revenue_amount,
            :fee_percentage, :calculated_fee, :plan_type, :attribution_window_days,
            :billing_status, :billed_at, :retry_count, :last_retry_at,
            :shopify_usage_charge_id, :created_at
        )
    """), data)
    db_session.commit()
    return data


@pytest.fixture
def charged_billing_event(db_session, test_factory) -> Dict[str, Any]:
    """Create a charged billing event fixture"""
    store = test_factory.create_store()
    store_id = UUID(store['id'])
    event_id = uuid4()
    order_id = uuid4()
    message_id = uuid4()
    
    now = datetime.now(timezone.utc)
    
    data = {
        'id': str(event_id),
        'tenant_id': str(uuid4()),
        'store_id': str(store_id),
        'order_id': str(order_id),
        'message_id': str(message_id),
        'revenue_amount': 500.00,
        'fee_percentage': 1.50,
        'calculated_fee': 7.50,
        'plan_type': 'growth',
        'attribution_window_days': 7,
        'billing_status': 'charged',
        'billed_at': now - timedelta(hours=1),
        'retry_count': 0,
        'last_retry_at': None,
        'shopify_usage_charge_id': f'usage_charge_{event_id}',
        'created_at': now - timedelta(days=2),
    }
    
    db_session.execute(text("""
        INSERT INTO billing_events (
            id, tenant_id, store_id, order_id, message_id, revenue_amount,
            fee_percentage, calculated_fee, plan_type, attribution_window_days,
            billing_status, billed_at, retry_count, last_retry_at,
            shopify_usage_charge_id, created_at
        ) VALUES (
            :id, :tenant_id, :store_id, :order_id, :message_id, :revenue_amount,
            :fee_percentage, :calculated_fee, :plan_type, :attribution_window_days,
            :billing_status, :billed_at, :retry_count, :last_retry_at,
            :shopify_usage_charge_id, :created_at
        )
    """), data)
    db_session.commit()
    return data


# =============================================================================
# Mock Fixtures for Shopify API
# =============================================================================

@pytest.fixture
def mock_shopify_graphql_success(monkeypatch):
    """Mock successful Shopify GraphQL response"""
    async def mock_make_request(shop_domain, access_token, query, variables=None):
        return {
            "data": {
                "appSubscriptionCreate": {
                    "appSubscription": {
                        "id": "gid://shopify/AppSubscription/1234567890",
                        "name": variables.get("name", "Test Plan"),
                        "status": "PENDING",
                        "test": variables.get("test", False),
                        "createdAt": datetime.now(timezone.utc).isoformat(),
                        "currentPeriodEnd": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
                    },
                    "confirmationUrl": "https://test-store.myshopify.com/admin/apps/yona-marketing/billing/confirm",
                    "userErrors": []
                }
            }
        }
    
    monkeypatch.setattr(
        'app.services.shopify_billing_service.ShopifyBillingService._make_graphql_request',
        mock_make_request
    )
    return mock_make_request


@pytest.fixture
def mock_shopify_graphql_error(monkeypatch):
    """Mock Shopify GraphQL error response"""
    async def mock_make_request(shop_domain, access_token, query, variables=None):
        return {
            "data": {
                "appSubscriptionCreate": {
                    "appSubscription": None,
                    "confirmationUrl": None,
                    "userErrors": [
                        {"field": ["lineItems"], "message": "Invalid pricing details"}
                    ]
                }
            }
        }
    
    monkeypatch.setattr(
        'app.services.shopify_billing_service.ShopifyBillingService._make_graphql_request',
        mock_make_request
    )
    return mock_make_request


@pytest.fixture
def mock_shopify_usage_charge_success(monkeypatch):
    """Mock successful Shopify usage charge creation"""
    async def mock_create_usage_charge(store_id, description, price, reference):
        return {
            "success": True,
            "usage_charge_id": f"usage_charge_{uuid4()}",
            "price": price,
            "description": description
        }
    
    monkeypatch.setattr(
        'app.services.shopify_billing_service.ShopifyBillingService.create_usage_charge',
        mock_create_usage_charge
    )
    return mock_create_usage_charge


@pytest.fixture
def mock_shopify_usage_charge_failure(monkeypatch):
    """Mock failed Shopify usage charge creation"""
    async def mock_create_usage_charge(store_id, description, price, reference):
        return {
            "success": False,
            "error": "Usage charge cap exceeded",
            "usage_charge_id": None
        }
    
    monkeypatch.setattr(
        'app.services.shopify_billing_service.ShopifyBillingService.create_usage_charge',
        mock_create_usage_charge
    )
    return mock_create_usage_charge


@pytest.fixture
def valid_webhook_payload():
    """Return a valid Shopify webhook payload"""
    return {
        "app_subscription": {
            "id": "gid://shopify/AppSubscription/1234567890",
            "name": "Growth",
            "status": "ACTIVE",
            "test": False,
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "currentPeriodEnd": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        },
        "shop_domain": "test-store.myshopify.com"
    }


@pytest.fixture
def valid_webhook_hmac(valid_webhook_payload):
    """Generate a valid HMAC for webhook testing"""
    import hmac
    import hashlib
    import json
    
    payload_bytes = json.dumps(valid_webhook_payload).encode('utf-8')
    secret = 'test_webhook_secret'
    
    return hmac.new(
        secret.encode('utf-8'),
        payload_bytes,
        hashlib.sha256
    ).hexdigest()
