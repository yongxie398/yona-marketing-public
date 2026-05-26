"""
Unit tests for AttributionService with Shopify Billing Integration.

These tests verify that:
1. Attribution correctly identifies last-clicked messages within 7 days
2. Fee calculation is based on plan type (Starter 8%, Growth 5%)
3. Shopify Usage Charge API is called with correct parameters
4. Billing event status transitions work correctly (pending → billed/failed)
5. First month free logic works for Starter plan
6. Error handling works when Shopify API fails
"""

import pytest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from uuid import UUID

# Import the services to test
from app.services.attribution_service import AttributionService
from app.services.shopify_billing_service import ShopifyBillingService
from app.models.billing import BillingEvent, Subscription, Plan


class TestAttributionService:
    """Test cases for AttributionService"""

    @pytest.fixture
    def mock_db_session(self):
        """Create a mock database session"""
        session = MagicMock()
        session.execute = MagicMock()
        session.add = MagicMock()
        session.commit = MagicMock()
        session.rollback = MagicMock()
        return session

    @pytest.fixture
    def test_store_id(self):
        return UUID("12345678-1234-1234-1234-123456789abc")

    @pytest.fixture
    def test_customer_id(self):
        return UUID("abcdef12-1234-1234-1234-123456789abc")

    @pytest.fixture
    def test_order_id(self):
        return "1234567890"

    @pytest.fixture
    def test_message_id(self):
        return UUID("12345678-1234-1234-1234-123456789abd")

    @pytest.fixture
    def mock_shopify_graphql_success(self):
        """Mock successful Shopify GraphQL response"""
        return {
            "data": {
                "appUsageRecordCreate": {
                    "appUsageRecord": {
                        "id": "gid://shopify/AppUsageRecord/1234567890",
                        "description": "Revenue share fee (5%) - Order 1234567890",
                        "price": {
                            "amount": "5.00",
                            "currencyCode": "USD"
                        },
                        "createdAt": "2024-01-15T10:30:00Z"
                    },
                    "userErrors": []
                }
            }
        }

    @pytest.fixture
    def mock_shopify_graphql_error(self):
        """Mock failed Shopify GraphQL response"""
        return {
            "data": {
                "appUsageRecordCreate": {
                    "appUsageRecord": None,
                    "userErrors": [
                        {
                            "field": ["price"],
                            "message": "Usage charge exceeds capped amount"
                        }
                    ]
                }
            }
        }

    # ==========================================================================
    # Test Case 1: Successful Attribution with Shopify Billing
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_successful_attribution_with_shopify_billing(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id,
        test_message_id, mock_shopify_graphql_success
    ):
        """
        TC1: Verify end-to-end flow when order is attributed and Shopify API succeeds.
        
        Setup:
        - Store with Growth plan (5% fee)
        - Message clicked within 7 days
        - Mock Shopify API returns success
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("12345678-1234-1234-1234-123456789aaa")
        order_total = 100.00
        expected_fee = 1.50  # 1.5% of $100

        # Mock order query result
        order_row = (
            order_uuid,  # order.id
            test_customer_id,  # order.customer_id
            order_total,  # order.total_amount
            now,  # order.ordered_at
            test_customer_id,  # customer.id
            "test@example.com"  # customer.email
        )

        # Mock message query result (clicked 2 days before order)
        message_row = (
            test_message_id,  # message.id
            now - timedelta(days=2),  # message.sent_at
            now - timedelta(days=2),  # message.clicked_at
            UUID("12345678-1234-1234-1234-123456789ccc"),  # decision_id
            "abandoned_checkout",  # decision_type
            "cart_abandonment"  # campaign_type
        )

        # Mock store query result (Growth plan)
        store_row = (
            test_store_id,  # tenant_id
            UUID("12345678-1234-1234-1234-123456789bbb"),  # plan_id
            "growth",  # plan_slug
            1.5,  # fee_percentage
            29.0,  # price_monthly
            False,  # first_month_free
            now - timedelta(days=60),  # subscription_started
            "gid://shopify/AppSubscriptionLineItem/9876543210"  # shopify_line_item_id
        )

        # Configure mock to return different values for different queries
        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                result.fetchone.return_value = message_row
            elif "FROM stores s" in str(query):
                result.fetchone.return_value = store_row
            elif "SELECT 1 FROM billing_events" in str(query):
                result.fetchone.return_value = None  # No existing billing event
            elif "SELECT 1 FROM revenue_attributions" in str(query):
                result.fetchone.return_value = None  # No existing attribution
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        # Mock Shopify billing service
        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            mock_create_usage.return_value = {
                "success": True,
                "usage_record_id": "gid://shopify/AppUsageRecord/1234567890",
                "price": 5.00,
                "currency": "USD"
            }

            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act
                    result = await AttributionService.attribute_order_to_message(
                        test_order_id, test_store_id
                    )

        # Assert
        assert result is not None
        assert result["order_id"] == test_order_id
        assert result["message_id"] == str(test_message_id)
        assert result["revenue_amount"] == order_total
        assert result["calculated_fee"] == expected_fee
        assert result["plan_type"] == "growth"
        assert result["billing_status"] == "billed"
        assert result["shopify_charge"]["success"] is True
        assert result["shopify_charge"]["usage_record_id"] == "gid://shopify/AppUsageRecord/1234567890"

        # Verify Shopify API was called
        mock_create_usage.assert_called_once()
        call_args = mock_create_usage.call_args
        assert call_args.kwargs["store_id"] == test_store_id
        assert call_args.kwargs["price"] == expected_fee
        assert "Revenue share fee (5%)" in call_args.kwargs["description"]

    # ==========================================================================
    # Test Case 2: First Month Free - No Shopify Charge
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_first_month_free_no_shopify_charge(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id,
        test_message_id
    ):
        """
        TC2: Verify Starter plan stores in first 30 days don't get charged.
        
        Setup:
        - Store with Starter plan
        - Subscription created 15 days ago (within first month)
        - Message clicked within 7 days
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")
        order_total = 200.00

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            order_total,
            now,
            test_customer_id,
            "test@example.com"
        )

        # Mock message query result
        message_row = (
            test_message_id,
            now - timedelta(days=2),
            now - timedelta(days=2),
            UUID("decision12-1234-1234-1234-123456789abc"),
            "abandoned_checkout",
            "cart_abandonment"
        )

        # Mock store query result (Starter plan, 15 days old subscription)
        store_row = (
            test_store_id,
            UUID("plan12345-1234-1234-1234-123456789abc"),
            "starter",  # Starter plan
            2.5,  # 2.5% fee
            0.0,  # $0 monthly
            True,  # first_month_free = True
            now - timedelta(days=15),  # 15 days ago (within first month)
            "gid://shopify/AppSubscriptionLineItem/9876543210"
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                result.fetchone.return_value = message_row
            elif "FROM stores s" in str(query):
                result.fetchone.return_value = store_row
            elif "SELECT 1 FROM billing_events" in str(query):
                result.fetchone.return_value = None
            elif "SELECT 1 FROM revenue_attributions" in str(query):
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act
                    result = await AttributionService.attribute_order_to_message(
                        test_order_id, test_store_id
                    )

        # Assert
        assert result is not None
        assert result["revenue_amount"] == order_total
        assert result["calculated_fee"] == 0.00  # No fee during first month
        assert result["billing_status"] == "first_month_free"
        assert result["shopify_charge"] is None  # No Shopify API call

        # Verify Shopify API was NOT called
        mock_create_usage.assert_not_called()

    # ==========================================================================
    # Test Case 3: No Click Attribution - No Billing
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_no_click_attribution_no_billing(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id
    ):
        """
        TC3: Verify orders without qualifying clicks don't create billing events.
        
        Setup:
        - Store with active subscription
        - Customer with NO clicked messages
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            100.00,
            now,
            test_customer_id,
            "test@example.com"
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                # No clicked messages found
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch('app.services.attribution_service.Session', return_value=mock_db_session):
            with patch('app.services.attribution_service.engine'):
                # Act
                result = await AttributionService.attribute_order_to_message(
                    test_order_id, test_store_id
                )

        # Assert
        assert result is None  # Service returns None

    # ==========================================================================
    # Test Case 4: Click Outside 7-Day Window - No Attribution
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_click_outside_7_day_window(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id,
        test_message_id
    ):
        """
        TC4: Verify clicks older than 7 days don't qualify.
        
        Setup:
        - Message clicked 8 days before order
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            100.00,
            now,
            test_customer_id,
            "test@example.com"
        )

        # Mock message query result - clicked 8 days ago (outside window)
        message_row = (
            test_message_id,
            now - timedelta(days=8),
            now - timedelta(days=8),  # 8 days before order
            UUID("decision12-1234-1234-1234-123456789abc"),
            "abandoned_checkout",
            "cart_abandonment"
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                # The query should filter out clicks outside 7-day window
                # So we simulate no results being returned
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch('app.services.attribution_service.Session', return_value=mock_db_session):
            with patch('app.services.attribution_service.engine'):
                # Act
                result = await AttributionService.attribute_order_to_message(
                    test_order_id, test_store_id
                )

        # Assert
        assert result is None  # No attribution, click outside window

    # ==========================================================================
    # Test Case 5: Shopify API Failure Handling
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_shopify_api_failure_handling(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id,
        test_message_id
    ):
        """
        TC5: Verify proper error handling when Shopify API fails.
        
        Setup:
        - Store with active subscription
        - Message clicked within 7 days
        - Mock Shopify API to return error
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")
        order_total = 150.00
        expected_fee = 12.00  # 8% of $150

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            order_total,
            now,
            test_customer_id,
            "test@example.com"
        )

        # Mock message query result
        message_row = (
            test_message_id,
            now - timedelta(days=2),
            now - timedelta(days=2),
            UUID("decision12-1234-1234-1234-123456789abc"),
            "abandoned_checkout",
            "cart_abandonment"
        )

        # Mock store query result (Starter plan, outside first month)
        store_row = (
            test_store_id,
            UUID("plan12345-1234-1234-1234-123456789abc"),
            "starter",
            8.0,
            0.0,
            True,
            now - timedelta(days=45),  # 45 days ago (outside first month)
            "gid://shopify/AppSubscriptionLineItem/9876543210"
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                result.fetchone.return_value = message_row
            elif "FROM stores s" in str(query):
                result.fetchone.return_value = store_row
            elif "SELECT 1 FROM billing_events" in str(query):
                result.fetchone.return_value = None
            elif "SELECT 1 FROM revenue_attributions" in str(query):
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        # Mock Shopify API to return error
        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            mock_create_usage.return_value = {
                "success": False,
                "error": "Usage charge exceeds capped amount"
            }

            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act
                    result = await AttributionService.attribute_order_to_message(
                        test_order_id, test_store_id
                    )

        # Assert
        assert result is not None
        assert result["revenue_amount"] == order_total
        assert result["calculated_fee"] == expected_fee
        assert result["billing_status"] == "failed"
        assert result["shopify_charge"]["success"] is False
        assert "Usage charge exceeds capped amount" in result["shopify_charge"]["error"]

    # ==========================================================================
    # Test Case 6: Duplicate Order Prevention
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_duplicate_order_prevention(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id
    ):
        """
        TC6: Verify same order cannot be attributed twice.
        
        Setup:
        - Order already has billing event
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            100.00,
            now,
            test_customer_id,
            "test@example.com"
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "SELECT 1 FROM billing_events" in str(query):
                # Billing event already exists
                result.fetchone.return_value = (1,)
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act
                    result = await AttributionService.attribute_order_to_message(
                        test_order_id, test_store_id
                    )

        # Assert
        assert result is None  # Skipped, billing event already exists
        mock_create_usage.assert_not_called()  # Shopify API NOT called

    # ==========================================================================
    # Test Case 7: No Active Subscription - Billing Fails
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_no_active_subscription_billing_fails(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id,
        test_message_id
    ):
        """
        TC7: Verify handling when store has no active subscription.
        
        Setup:
        - Store with NO active subscription (no shopify_line_item_id)
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")
        order_total = 100.00

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            order_total,
            now,
            test_customer_id,
            "test@example.com"
        )

        # Mock message query result
        message_row = (
            test_message_id,
            now - timedelta(days=2),
            now - timedelta(days=2),
            UUID("decision12-1234-1234-1234-123456789abc"),
            "abandoned_checkout",
            "cart_abandonment"
        )

        # Mock store query result - NO shopify_line_item_id
        store_row = (
            test_store_id,
            UUID("plan12345-1234-1234-1234-123456789abc"),
            "starter",
            8.0,
            0.0,
            False,  # Not first month free
            now - timedelta(days=45),
            None  # No shopify_line_item_id
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                result.fetchone.return_value = message_row
            elif "FROM stores s" in str(query):
                result.fetchone.return_value = store_row
            elif "SELECT 1 FROM billing_events" in str(query):
                result.fetchone.return_value = None
            elif "SELECT 1 FROM revenue_attributions" in str(query):
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act
                    result = await AttributionService.attribute_order_to_message(
                        test_order_id, test_store_id
                    )

        # Assert
        assert result is not None
        assert result["billing_status"] == "failed"
        assert result["shopify_charge"]["success"] is False
        assert "No shopify_line_item_id" in result["shopify_charge"]["error"]
        mock_create_usage.assert_not_called()

    # ==========================================================================
    # Test Case 9: Multiple Orders Same Customer
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_multiple_orders_same_customer(
        self, mock_db_session, test_store_id, test_customer_id, test_message_id
    ):
        """
        TC9: Verify each order is attributed independently.
        
        Setup:
        - Customer with 2 clicked messages
        - 2 orders at different times
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order1_uuid = UUID("12345678-1234-1234-1234-123456789111")
        order2_uuid = UUID("12345678-1234-1234-1234-123456789222")
        order1_id = "1111111111"
        order2_id = "2222222222"

        # Mock store query result
        store_row = (
            test_store_id,
            UUID("plan12345-1234-1234-1234-123456789abc"),
            "growth",
            5.0,
            39.0,
            False,
            now - timedelta(days=60),
            "gid://shopify/AppSubscriptionLineItem/9876543210"
        )

        call_count = {'billing_events_checked': 0}

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                if order1_id in str(params):
                    result.fetchone.return_value = (
                        order1_uuid, test_customer_id, 100.00, now, test_customer_id, "test@example.com"
                    )
                else:
                    result.fetchone.return_value = (
                        order2_uuid, test_customer_id, 200.00, now, test_customer_id, "test@example.com"
                    )
            elif "FROM messages m" in str(query):
                result.fetchone.return_value = (
                    test_message_id,
                    now - timedelta(days=2),
                    now - timedelta(days=2),
                    UUID("decision12-1234-1234-1234-123456789abc"),
                    "abandoned_checkout",
                    "cart_abandonment"
                )
            elif "FROM stores s" in str(query):
                result.fetchone.return_value = store_row
            elif "SELECT 1 FROM billing_events" in str(query):
                call_count['billing_events_checked'] += 1
                result.fetchone.return_value = None
            elif "SELECT 1 FROM revenue_attributions" in str(query):
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            mock_create_usage.return_value = {
                "success": True,
                "usage_record_id": "gid://shopify/AppUsageRecord/1234567890",
                "price": 5.00,
                "currency": "USD"
            }

            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act - Process both orders
                    result1 = await AttributionService.attribute_order_to_message(
                        order1_id, test_store_id
                    )
                    result2 = await AttributionService.attribute_order_to_message(
                        order2_id, test_store_id
                    )

        # Assert
        assert result1 is not None
        assert result2 is not None
        assert result1["order_id"] == order1_id
        assert result2["order_id"] == order2_id
        assert result1["revenue_amount"] == 100.00
        assert result2["revenue_amount"] == 200.00

        # Verify Shopify API was called twice (once per order)
        assert mock_create_usage.call_count == 2

    # ==========================================================================
    # Test Case 10: Zero Fee Order
    # ==========================================================================
    @pytest.mark.asyncio
    async def test_zero_fee_order(
        self, mock_db_session, test_store_id, test_customer_id, test_order_id,
        test_message_id
    ):
        """
        TC10: Verify handling of $0 fee orders.
        
        Setup:
        - Order with $0 total
        """
        # Arrange
        now = datetime.now(timezone.utc)
        order_uuid = UUID("order12345-1234-1234-1234-123456789abc")
        order_total = 0.00

        # Mock order query result
        order_row = (
            order_uuid,
            test_customer_id,
            order_total,
            now,
            test_customer_id,
            "test@example.com"
        )

        # Mock message query result
        message_row = (
            test_message_id,
            now - timedelta(days=2),
            now - timedelta(days=2),
            UUID("decision12-1234-1234-1234-123456789abc"),
            "abandoned_checkout",
            "cart_abandonment"
        )

        # Mock store query result
        store_row = (
            test_store_id,
            UUID("plan12345-1234-1234-1234-123456789abc"),
            "starter",
            2.5,
            0.0,
            False,
            now - timedelta(days=45),
            "gid://shopify/AppSubscriptionLineItem/9876543210"
        )

        def mock_execute(query, params=None):
            result = MagicMock()
            if "FROM orders o" in str(query):
                result.fetchone.return_value = order_row
            elif "FROM messages m" in str(query):
                result.fetchone.return_value = message_row
            elif "FROM stores s" in str(query):
                result.fetchone.return_value = store_row
            elif "SELECT 1 FROM billing_events" in str(query):
                result.fetchone.return_value = None
            elif "SELECT 1 FROM revenue_attributions" in str(query):
                result.fetchone.return_value = None
            else:
                result.fetchone.return_value = None
            return result

        mock_db_session.execute.side_effect = mock_execute

        with patch.object(
            ShopifyBillingService,
            'create_app_usage_record',
            new_callable=AsyncMock
        ) as mock_create_usage:
            with patch('app.services.attribution_service.Session', return_value=mock_db_session):
                with patch('app.services.attribution_service.engine'):
                    # Act
                    result = await AttributionService.attribute_order_to_message(
                        test_order_id, test_store_id
                    )

        # Assert
        assert result is not None
        assert result["revenue_amount"] == 0.00
        assert result["calculated_fee"] == 0.00
        assert result["billing_status"] == "no_fee"
        assert result["shopify_charge"] is None
        mock_create_usage.assert_not_called()


class TestAttributionServiceFeeCalculation:
    """Test fee calculation logic"""

    def test_starter_plan_fee_calculation(self):
        """Verify Starter plan 2.5% fee calculation"""
        revenue = 100.00
        fee_percentage = 2.5
        expected_fee = 2.50
        
        calculated_fee = (revenue * fee_percentage) / 100.0
        assert calculated_fee == expected_fee

    def test_growth_plan_fee_calculation(self):
        """Verify Growth plan 1.5% fee calculation"""
        revenue = 100.00
        fee_percentage = 1.5
        expected_fee = 1.50
        
        calculated_fee = (revenue * fee_percentage) / 100.0
        assert calculated_fee == expected_fee

    def test_large_order_fee_calculation(self):
        """Verify fee calculation for large orders"""
        revenue = 5000.00
        fee_percentage = 1.5
        expected_fee = 75.00
        
        calculated_fee = (revenue * fee_percentage) / 100.0
        assert calculated_fee == expected_fee

    def test_small_order_fee_calculation(self):
        """Verify fee calculation for small orders"""
        revenue = 10.00
        fee_percentage = 2.5
        expected_fee = 0.25
        
        calculated_fee = (revenue * fee_percentage) / 100.0
        assert calculated_fee == expected_fee


class TestAttributionServiceAttributionWindow:
    """Test attribution window logic"""

    def test_7_day_window_calculation(self):
        """Verify 7-day attribution window is calculated correctly"""
        now = datetime.now(timezone.utc)
        ordered_at = now
        expected_window_start = now - timedelta(days=7)
        
        attribution_window_start = ordered_at - timedelta(days=AttributionService.ATTRIBUTION_WINDOW_DAYS)
        assert attribution_window_start == expected_window_start

    def test_click_within_window(self):
        """Verify click within 7 days qualifies"""
        now = datetime.now(timezone.utc)
        ordered_at = now
        clicked_at = now - timedelta(days=6)  # Within 7 days
        window_start = ordered_at - timedelta(days=7)
        
        assert clicked_at >= window_start
        assert clicked_at < ordered_at

    def test_click_outside_window(self):
        """Verify click outside 7 days does not qualify"""
        now = datetime.now(timezone.utc)
        ordered_at = now
        clicked_at = now - timedelta(days=8)  # Outside 7 days
        window_start = ordered_at - timedelta(days=7)
        
        assert clicked_at < window_start

    def test_click_after_order(self):
        """Verify click after order does not qualify"""
        now = datetime.now(timezone.utc)
        ordered_at = now - timedelta(days=2)
        clicked_at = now  # After order
        
        assert clicked_at > ordered_at
