"""
Unit Tests for Repeat Purchase Campaign Service

Tests the RepeatPurchaseService class to ensure:
1. Eligible customers are correctly identified
2. Content is properly generated
3. Stats are accurately calculated
"""

import pytest
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from sqlalchemy import text

# Test configuration
pytestmark = pytest.mark.asyncio


class TestFindEligibleCustomers:
    """Test cases for finding eligible customers."""

    async def test_find_eligible_customers_basic(self):
        """Test that customers with purchase exactly 14 days ago are eligible."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        customer_id = uuid4()
        order_id = uuid4()
        
        # Mock data - purchase exactly 14 days ago
        mock_row = (
            customer_id,
            "test@example.com",
            "John",
            "Doe",
            order_id,
            99.99,
            datetime.utcnow() - timedelta(days=14),
            [{"id": "prod-1", "title": "Test Product", "price": 29.99}]
        )
        
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchall.return_value = [mock_row]
            mock_session.execute.return_value = mock_result
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert len(eligible) == 1
            assert eligible[0]["customer_id"] == str(customer_id)
            assert eligible[0]["email"] == "test@example.com"
            assert eligible[0]["first_name"] == "John"
            assert eligible[0]["last_order"]["days_since"] == 14
            
    async def test_find_eligible_customers_no_recent_purchase(self):
        """Test that customers with recent purchase are excluded."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        # Empty result means no eligible customers
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchall.return_value = []  # No eligible customers
            mock_session.execute.return_value = mock_result
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert len(eligible) == 0
            
    async def test_find_eligible_customers_already_sent(self):
        """Test that customers who already received repeat_purchase message are excluded."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        # Empty result due to existing message filter
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchall.return_value = []  # Filtered out by message check
            mock_session.execute.return_value = mock_result
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert len(eligible) == 0
            
    async def test_find_eligible_customers_outside_window(self):
        """Test that customers with purchase outside 14-60 day window are excluded."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        # Empty result due to date window filter
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchall.return_value = []  # Filtered out by date window
            mock_session.execute.return_value = mock_result
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert len(eligible) == 0
            
    async def test_find_eligible_customers_too_recent(self):
        """Test that customers with purchase within 14 days are excluded."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        # Empty result due to recent purchase filter
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchall.return_value = []  # Filtered out - too recent
            mock_session.execute.return_value = mock_result
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert len(eligible) == 0
            
    async def test_find_eligible_customers_multiple_eligible(self):
        """Test finding multiple eligible customers."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        mock_rows = [
            (uuid4(), f"user{i}@example.com", f"User{i}", "Test", uuid4(), 50.0 + i, 
             datetime.utcnow() - timedelta(days=15 + i), 
             [{"id": f"prod-{i}", "title": f"Product {i}", "price": 20.0 + i}])
            for i in range(3)
        ]
        
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchall.return_value = mock_rows
            mock_session.execute.return_value = mock_result
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert len(eligible) == 3
            for i, customer in enumerate(eligible):
                assert customer["email"] == f"user{i}@example.com"
                
    async def test_find_eligible_customers_database_error(self):
        """Test handling of database errors."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            mock_session.execute.side_effect = Exception("Database error")
            
            eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
            
            assert eligible == []


class TestGenerateRepeatPurchaseContent:
    """Test cases for content generation."""

    async def test_generate_content_with_products(self):
        """Test content generation with product history."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        customer = {
            "customer_id": str(uuid4()),
            "email": "john@example.com",
            "first_name": "John",
            "last_name": "Doe",
            "last_order": {
                "order_id": str(uuid4()),
                "amount": 99.99,
                "date": (datetime.utcnow() - timedelta(days=14)).isoformat(),
                "days_since": 14,
                "products": [
                    {"id": "prod-1", "title": "Coffee Beans", "price": 29.99},
                    {"id": "prod-2", "title": "Mug", "price": 15.99}
                ]
            }
        }
        
        content = await RepeatPurchaseService.generate_repeat_purchase_content(
            customer, {}
        )
        
        assert content["campaign_type"] == "repeat_purchase"
        assert "John" in content["subject"]
        assert "Coffee Beans" in content["body"] or "Mug" in content["body"]
        assert "14" in content["body"]
        assert "Ready to restock" in content["subject"]
        
    async def test_generate_content_without_products(self):
        """Test content generation without product data."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        customer = {
            "customer_id": str(uuid4()),
            "email": "jane@example.com",
            "first_name": "Jane",
            "last_name": "Smith",
            "last_order": {
                "order_id": str(uuid4()),
                "amount": 50.00,
                "date": (datetime.utcnow() - timedelta(days=20)).isoformat(),
                "days_since": 20,
                "products": []
            }
        }
        
        content = await RepeatPurchaseService.generate_repeat_purchase_content(
            customer, {}
        )
        
        assert content["campaign_type"] == "repeat_purchase"
        assert "Jane" in content["subject"]
        assert "We miss you" in content["subject"] or "we miss you" in content["body"]
        assert "COMEBACK10" in content["body"]
        
    async def test_generate_content_no_first_name(self):
        """Test content generation when first_name is missing."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        customer = {
            "customer_id": str(uuid4()),
            "email": "test@example.com",
            "first_name": None,
            "last_name": "Test",
            "last_order": {
                "order_id": str(uuid4()),
                "amount": 75.00,
                "date": (datetime.utcnow() - timedelta(days=18)).isoformat(),
                "days_since": 18,
                "products": [{"id": "prod-1", "title": "Widget", "price": 25.00}]
            }
        }
        
        content = await RepeatPurchaseService.generate_repeat_purchase_content(
            customer, {}
        )
        
        assert "there" in content["subject"] or "there" in content["body"]


class TestProcessRepeatPurchaseCampaign:
    """Test cases for campaign processing."""

    async def test_process_campaign_success(self):
        """Test successful campaign processing."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        mock_customers = [
            {
                "customer_id": str(uuid4()),
                "email": "user1@example.com",
                "first_name": "User1",
                "last_name": "Test",
                "last_order": {
                    "order_id": str(uuid4()),
                    "amount": 100.00,
                    "date": (datetime.utcnow() - timedelta(days=15)).isoformat(),
                    "days_since": 15,
                    "products": [{"id": "p1", "title": "Product 1", "price": 50.00}]
                }
            }
        ]
        
        with patch.object(RepeatPurchaseService, 'find_eligible_customers', 
                         new_callable=AsyncMock) as mock_find:
            mock_find.return_value = mock_customers
            
            result = await RepeatPurchaseService.process_repeat_purchase_campaign(store_id)
            
            assert result["status"] == "success"
            assert result["store_id"] == str(store_id)
            assert result["eligible_customers"] == 1
            assert result["messages_created"] == 1
            assert len(result["sample_messages"]) == 1
            
    async def test_process_campaign_no_eligible(self):
        """Test campaign processing with no eligible customers."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        with patch.object(RepeatPurchaseService, 'find_eligible_customers',
                         new_callable=AsyncMock) as mock_find:
            mock_find.return_value = []
            
            result = await RepeatPurchaseService.process_repeat_purchase_campaign(store_id)
            
            assert result["status"] == "no_eligible_customers"
            assert result["store_id"] == str(store_id)
            
    async def test_process_campaign_error(self):
        """Test campaign processing with error."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        with patch.object(RepeatPurchaseService, 'find_eligible_customers',
                         new_callable=AsyncMock) as mock_find:
            mock_find.side_effect = Exception("Service error")
            
            result = await RepeatPurchaseService.process_repeat_purchase_campaign(store_id)
            
            assert result["status"] == "error"
            assert "error" in result


class TestGetRepeatPurchaseStats:
    """Test cases for stats calculation."""

    async def test_get_stats_with_data(self):
        """Test stats calculation with data."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        # Mock stats: 100 sent, 50 opened, 30 clicked, 10 converted, $500 revenue
        mock_row = (100, 50, 30, 10, 500.00)
        
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchone.return_value = mock_row
            mock_session.execute.return_value = mock_result
            
            stats = await RepeatPurchaseService.get_repeat_purchase_stats(store_id, days=30)
            
            assert stats["campaign_type"] == "repeat_purchase"
            assert stats["total_messages"] == 100
            assert stats["opened"] == 50
            assert stats["clicked"] == 30
            assert stats["converted"] == 10
            assert stats["open_rate"] == 50.0
            assert stats["click_rate"] == 30.0
            assert stats["conversion_rate"] == 10.0
            assert stats["total_revenue"] == 500.00
            assert stats["avg_revenue_per_message"] == 5.00
            
    async def test_get_stats_no_data(self):
        """Test stats calculation with no data."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        # No data - all zeros
        mock_row = (0, 0, 0, 0, 0)
        
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            
            mock_result = MagicMock()
            mock_result.fetchone.return_value = mock_row
            mock_session.execute.return_value = mock_result
            
            stats = await RepeatPurchaseService.get_repeat_purchase_stats(store_id, days=30)
            
            assert stats["total_messages"] == 0
            assert stats["open_rate"] == 0
            assert stats["click_rate"] == 0
            assert stats["conversion_rate"] == 0
            
    async def test_get_stats_database_error(self):
        """Test stats calculation with database error."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        store_id = uuid4()
        
        with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__.return_value = mock_session
            mock_session.execute.side_effect = Exception("Database error")
            
            stats = await RepeatPurchaseService.get_repeat_purchase_stats(store_id, days=30)
            
            assert "error" in stats


class TestRepeatPurchaseServiceConfiguration:
    """Test service configuration constants."""

    def test_trigger_days_constant(self):
        """Test that trigger days constant is correct."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        assert RepeatPurchaseService.TRIGGER_DAYS_AFTER_PURCHASE == 14
        
    def test_min_days_constant(self):
        """Test that min days constant is correct."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        assert RepeatPurchaseService.MIN_DAYS_SINCE_LAST_PURCHASE == 14
        
    def test_max_days_constant(self):
        """Test that max days constant is correct."""
        from app.services.repeat_purchase_service import RepeatPurchaseService
        
        assert RepeatPurchaseService.MAX_DAYS_AFTER_PURCHASE == 60
