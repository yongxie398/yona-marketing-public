"""
Simple test runner for Repeat Purchase Service tests.
This script runs basic validation without requiring pytest installation.
"""

import sys
import asyncio
from datetime import datetime, timedelta
from uuid import uuid4
from unittest.mock import Mock, patch, AsyncMock, MagicMock

# Add app to path
sys.path.insert(0, 'app')

def test_constants():
    """Test service configuration constants."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing configuration constants...")
    assert RepeatPurchaseService.TRIGGER_DAYS_AFTER_PURCHASE == 14, "TRIGGER_DAYS should be 14"
    assert RepeatPurchaseService.MIN_DAYS_SINCE_LAST_PURCHASE == 14, "MIN_DAYS should be 14"
    assert RepeatPurchaseService.MAX_DAYS_AFTER_PURCHASE == 60, "MAX_DAYS should be 60"
    print("✓ Configuration constants passed")

async def test_find_eligible_customers_basic():
    """Test that customers with purchase exactly 14 days ago are eligible."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing find_eligible_customers_basic...")
    store_id = uuid4()
    customer_id = uuid4()
    order_id = uuid4()
    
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
        
        assert len(eligible) == 1, f"Expected 1 eligible customer, got {len(eligible)}"
        assert eligible[0]["customer_id"] == str(customer_id), "Customer ID mismatch"
        assert eligible[0]["email"] == "test@example.com", "Email mismatch"
        assert eligible[0]["first_name"] == "John", "First name mismatch"
        print("✓ find_eligible_customers_basic passed")

async def test_find_eligible_customers_empty():
    """Test that no eligible customers returns empty list."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing find_eligible_customers_empty...")
    store_id = uuid4()
    
    with patch('app.services.repeat_purchase_service.Session') as mock_session_class:
        mock_session = MagicMock()
        mock_session_class.return_value.__enter__.return_value = mock_session
        
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute.return_value = mock_result
        
        eligible = await RepeatPurchaseService.find_eligible_customers(store_id)
        
        assert len(eligible) == 0, f"Expected 0 eligible customers, got {len(eligible)}"
        print("✓ find_eligible_customers_empty passed")

async def test_generate_content_with_products():
    """Test content generation with product history."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing generate_content_with_products...")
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
            ]
        }
    }
    
    content = await RepeatPurchaseService.generate_repeat_purchase_content(customer, {})
    
    assert content["campaign_type"] == "repeat_purchase", "Campaign type mismatch"
    assert "John" in content["subject"], "First name not in subject"
    assert "Coffee Beans" in content["body"] or "14" in content["body"], "Expected content not in body"
    print("✓ generate_content_with_products passed")

async def test_generate_content_without_products():
    """Test content generation without product data."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing generate_content_without_products...")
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
    
    content = await RepeatPurchaseService.generate_repeat_purchase_content(customer, {})
    
    assert content["campaign_type"] == "repeat_purchase", "Campaign type mismatch"
    assert "Jane" in content["subject"], "First name not in subject"
    print("✓ generate_content_without_products passed")

async def test_process_campaign_success():
    """Test successful campaign processing."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing process_campaign_success...")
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
        
        assert result["status"] == "success", f"Expected status 'success', got {result['status']}"
        assert result["store_id"] == str(store_id), "Store ID mismatch"
        assert result["eligible_customers"] == 1, f"Expected 1 eligible, got {result['eligible_customers']}"
        print("✓ process_campaign_success passed")

async def test_process_campaign_no_eligible():
    """Test campaign processing with no eligible customers."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing process_campaign_no_eligible...")
    store_id = uuid4()
    
    with patch.object(RepeatPurchaseService, 'find_eligible_customers',
                     new_callable=AsyncMock) as mock_find:
        mock_find.return_value = []
        
        result = await RepeatPurchaseService.process_repeat_purchase_campaign(store_id)
        
        assert result["status"] == "no_eligible_customers", f"Expected 'no_eligible_customers', got {result['status']}"
        print("✓ process_campaign_no_eligible passed")

async def test_get_stats_with_data():
    """Test stats calculation with data."""
    from app.services.repeat_purchase_service import RepeatPurchaseService
    
    print("Testing get_stats_with_data...")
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
        
        assert stats["campaign_type"] == "repeat_purchase", "Campaign type mismatch"
        assert stats["total_messages"] == 100, f"Expected 100 messages, got {stats['total_messages']}"
        assert stats["open_rate"] == 50.0, f"Expected 50% open rate, got {stats['open_rate']}"
        assert stats["conversion_rate"] == 10.0, f"Expected 10% conversion rate, got {stats['conversion_rate']}"
        print("✓ get_stats_with_data passed")

async def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("Running Repeat Purchase Service Tests")
    print("=" * 60)
    
    tests = [
        ("Constants", test_constants),
        ("Find Eligible Basic", test_find_eligible_customers_basic),
        ("Find Eligible Empty", test_find_eligible_customers_empty),
        ("Generate Content With Products", test_generate_content_with_products),
        ("Generate Content Without Products", test_generate_content_without_products),
        ("Process Campaign Success", test_process_campaign_success),
        ("Process Campaign No Eligible", test_process_campaign_no_eligible),
        ("Get Stats With Data", test_get_stats_with_data),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            if asyncio.iscoroutinefunction(test_func):
                await test_func()
            else:
                test_func()
            passed += 1
        except Exception as e:
            print(f"✗ {name} FAILED: {e}")
            failed += 1
    
    print("=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)
    
    return failed == 0

if __name__ == "__main__":
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
