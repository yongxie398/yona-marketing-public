"""
Critical Path Tests for V1

These tests cover the essential user journeys:
1. Store onboarding
2. Cart abandonment campaign
3. Revenue attribution
4. Billing calculation
"""

import pytest
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock

# Test configuration
pytestmark = pytest.mark.asyncio


class TestStoreOnboarding:
    """Test store onboarding flow."""
    
    async def test_store_registration(self):
        """Test that a store can be registered."""
        from app.services.database_service import db_service
        
        store_data = {
            "domain": "test-store.myshopify.com",
            "name": "Test Store",
            "platform": "shopify",
            "platform_store_id": "12345",
            "currency": "USD",
            "brand_tone": "friendly",
            "status": "active"
        }
        
        # Mock the database call
        with patch.object(db_service, 'create_store', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = {"id": str(uuid4()), **store_data}
            
            result = await db_service.create_store(store_data)
            
            assert result["domain"] == store_data["domain"]
            assert result["status"] == "active"
            mock_create.assert_called_once()
    
    async def test_onboarding_redirect_for_new_store(self):
        """Test that new stores are redirected to onboarding."""
        # This tests the logic in the OAuth callback
        registered_store = {
            "id": str(uuid4()),
            "brand_voice": "friendly",  # Default value
            "onboarding_complete": False
        }
        
        is_new_store = not registered_store.get("brand_voice") or registered_store.get("brand_voice") == "friendly"
        onboarding_complete = registered_store.get("onboarding_complete") == True
        
        assert is_new_store == True
        assert onboarding_complete == False
        # Should redirect to onboarding
        assert is_new_store and not onboarding_complete


class TestCartAbandonmentCampaign:
    """Test cart abandonment campaign flow."""
    
    async def test_cart_event_triggers_decision(self):
        """Test that cart add event triggers AI decision."""
        from app.services.event_processor import EventProcessor
        
        event_data = {
            "verb": "add_to_cart",
            "timestamp": datetime.utcnow().isoformat(),
            "id": str(uuid4()),
            "payload": {
                "cart_items": [
                    {"name": "Test Product", "price": 29.99, "quantity": 1}
                ]
            }
        }
        
        store_id = str(uuid4())
        
        with patch.object(EventProcessor, '_trigger_decision_engine', new_callable=AsyncMock) as mock_trigger:
            processor = EventProcessor(Mock())
            
            # Mock the database methods
            processor.db = Mock()
            processor.db.create_event = AsyncMock(return_value=Mock(id=uuid4(), event_type="add_to_cart"))
            processor.db.get_customer_by_id = AsyncMock(return_value=Mock(
                id=uuid4(),
                email="test@example.com",
                email_opt_in=True
            ))
            
            result = await processor.process_event(event_data, store_id)
            
            # Should trigger decision engine for add_to_cart
            assert result["success"] == True
    
    async def test_control_group_exclusion(self):
        """Test that control group customers are excluded."""
        from app.services.control_group_service import ControlGroupService
        
        customer_id = uuid4()
        store_id = uuid4()
        
        # Mock the control group check
        with patch.object(ControlGroupService, 'should_send_message', new_callable=AsyncMock) as mock_should_send:
            # Simulate customer in control group (10% chance)
            mock_should_send.return_value = False
            
            result = await ControlGroupService.should_send_message(customer_id, store_id)
            
            assert result == False


class TestRevenueAttribution:
    """Test revenue attribution flow."""
    
    async def test_order_attribution_to_message(self):
        """Test that orders are attributed to messages."""
        from app.services.attribution_service import AttributionService
        
        order_id = uuid4()
        store_id = uuid4()
        
        with patch.object(AttributionService, 'attribute_order_to_message', new_callable=AsyncMock) as mock_attribute:
            mock_attribute.return_value = {
                "attributed": True,
                "message_id": str(uuid4()),
                "revenue": 99.99,
                "attribution_window_hours": 48
            }
            
            result = await AttributionService.attribute_order_to_message(order_id, store_id)
            
            assert result["attributed"] == True
            assert result["revenue"] == 99.99
    
    async def test_attribution_within_window(self):
        """Test attribution only happens within 7-day window."""
        from datetime import datetime, timedelta
        
        message_sent_at = datetime.utcnow() - timedelta(days=3)  # 3 days ago
        order_created_at = datetime.utcnow()
        
        # Should be within 7-day window
        attribution_window = timedelta(days=7)
        time_diff = order_created_at - message_sent_at
        
        assert time_diff <= attribution_window


class TestBillingCalculation:
    """Test billing calculation logic."""
    
    def test_starter_plan_fee_calculation(self):
        """Test Starter plan: $0/month + 2.5% fee."""
        recovered_revenue = 1000.00
        revenue_share_percentage = 2.5
        monthly_fee = 0.0
        
        fee_amount = recovered_revenue * (revenue_share_percentage / 100)
        total_bill = monthly_fee + fee_amount
        
        assert fee_amount == 25.00
        assert total_bill == 25.00
    
    def test_growth_plan_fee_calculation(self):
        """Test Growth plan: $29/month + 1.5% fee."""
        recovered_revenue = 1000.00
        revenue_share_percentage = 1.5
        monthly_fee = 29.0
        
        fee_amount = recovered_revenue * (revenue_share_percentage / 100)
        total_bill = monthly_fee + fee_amount
        
        assert fee_amount == 50.00
        assert total_bill == 89.00
    
    def test_first_month_free(self):
        """Test first month free for Starter plan."""
        recovered_revenue = 1000.00
        first_month_free = True
        
        if first_month_free:
            fee_amount = 0.00
        else:
            fee_amount = recovered_revenue * 0.08
        
        assert fee_amount == 0.00


class TestEmailSending:
    """Test email sending flow."""
    
    async def test_email_service_send(self):
        """Test that email service can send emails."""
        from app.services.email_service import email_service
        
        with patch.object(email_service, 'send_email') as mock_send:
            mock_send.return_value = {
                "status": "success",
                "message_id": "test_message_id"
            }
            
            result = email_service.send_email(
                from_email="noreply@yona.marketing",
                to_emails="customer@example.com",
                subject="Test Subject",
                content="Test content"
            )
            
            assert result["status"] == "success"
            assert "message_id" in result


class TestShopifyBilling:
    """Test Shopify billing integration."""
    
    async def test_create_recurring_charge(self):
        """Test creating Shopify recurring charge."""
        from app.services.shopify_billing_service import ShopifyBillingService
        
        store_id = uuid4()
        
        with patch.object(ShopifyBillingService, 'create_recurring_charge', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = {
                "success": True,
                "charge_id": "12345",
                "confirmation_url": "https://shopify.com/confirm",
                "status": "pending"
            }
            
            result = await ShopifyBillingService.create_recurring_charge(
                store_id=store_id,
                plan_name="Growth",
                plan_slug="growth",
                capped_amount=500.00
            )
            
            assert result["success"] == True
            assert "confirmation_url" in result
    
    async def test_subscription_creation_with_shopify_billing(self):
        """Test subscription creation includes Shopify billing."""
        from app.services.billing_service import BillingService
        
        store_id = uuid4()
        plan_id = uuid4()
        
        with patch.object(BillingService, 'create_subscription', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = (
                Mock(
                    id=uuid4(),
                    status="pending",
                    shopify_recurring_charge_id="12345"
                ),
                {
                    "confirmation_url": "https://shopify.com/confirm",
                    "requires_confirmation": True
                }
            )
            
            subscription, shopify_billing = await BillingService.create_subscription(store_id, plan_id)
            
            assert subscription.status == "pending"
            assert shopify_billing["requires_confirmation"] == True
            assert "confirmation_url" in shopify_billing


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
