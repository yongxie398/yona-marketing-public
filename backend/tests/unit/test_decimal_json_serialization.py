"""
Unit tests for Decimal to float conversion in Shopify billing service.

This test verifies the fix for the error:
"Object of type Decimal is not JSON serializable"

The issue occurred when plan prices (stored as Numeric/Decimal in database)
were passed directly to GraphQL mutations without conversion to float.
"""
import pytest
import json
from decimal import Decimal
from uuid import UUID
from unittest.mock import patch, MagicMock, AsyncMock

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from app.services.shopify_billing_service import ShopifyBillingService


class TestDecimalJsonSerialization:
    """Test cases for Decimal to float conversion in billing service"""

    @pytest.fixture
    def test_store_id(self):
        return UUID("12345678-1234-1234-1234-123456789abc")

    @pytest.fixture
    def mock_store(self):
        store = MagicMock()
        store.id = UUID("12345678-1234-1234-1234-123456789abc")
        store.domain = "test-store.myshopify.com"
        store.access_token = "test-access-token"
        store.currency = "USD"
        return store

    @pytest.mark.asyncio
    async def test_update_app_subscription_plan_with_decimal_prices(self, test_store_id, mock_store):
        """
        Test that Decimal prices are properly converted to float for JSON serialization.
        
        This reproduces the bug where cancel_scheduled_plan_change fails with:
        "Object of type Decimal is not JSON serializable"
        
        The fix ensures new_base_price and capped_amount are converted to float
        before being passed to the GraphQL mutation.
        """
        # Arrange - Use Decimal values like they come from the database
        decimal_base_price = Decimal("29.00")  # Like Plan.price_monthly
        decimal_capped_amount = Decimal("500.00")
        
        captured_variables = {}
        
        async def mock_graphql_caller(shop_domain, access_token, query, variables=None, log_request=True):
            # Capture the variables to verify they're JSON serializable
            if variables:
                captured_variables.update(variables)
                # Try to serialize to JSON - this would fail with Decimal
                try:
                    json.dumps(variables)
                    json_serializable = True
                except TypeError as e:
                    json_serializable = False
                    raise AssertionError(f"Variables not JSON serializable: {e}. Variables: {variables}")
            
            if "GetShopInfo" in query:
                return {
                    "data": {
                        "shop": {
                            "id": "gid://shopify/Shop/123",
                            "name": "Test Store",
                            "email": "test@example.com",
                            "myshopifyDomain": "test-store.myshopify.com",
                            "plan": {
                                "displayName": "Development",
                                "partnerDevelopment": True,
                                "shopifyPlus": False
                            }
                        }
                    }
                }
            
            return {
                "data": {
                    "appSubscriptionCreate": {
                        "appSubscription": {
                            "id": "gid://shopify/AppSubscription/1234567890",
                            "name": "Yona Marketing - Growth",
                            "status": "pending",
                            "test": True,
                            "createdAt": "2024-01-15T10:30:00Z",
                            "currentPeriodEnd": "2024-02-15T10:30:00Z"
                        },
                        "confirmationUrl": "https://test-store.myshopify.com/admin/charges/confirm",
                        "userErrors": []
                    }
                }
            }

        with patch.object(ShopifyBillingService, '_make_graphql_request', side_effect=mock_graphql_caller):
            # Act - Call with Decimal values (like they come from database)
            result = await ShopifyBillingService.update_app_subscription_plan(
                store_id=test_store_id,
                store_domain="test-store.myshopify.com",
                access_token="test-token",
                current_subscription_id="sub_123",
                new_plan_name="Growth",
                new_plan_slug="growth",
                new_base_price=decimal_base_price,  # Decimal type
                revenue_share_percentage=1.5,
                return_url="https://test-store.myshopify.com/admin/apps/yona-marketing/billing",
                replacement_behavior="APPLY_IMMEDIATELY",
                capped_amount=decimal_capped_amount  # Decimal type
            )

        # Assert
        assert result["subscription_id"] == "1234567890"
        assert result["confirmation_url"] is not None
        
        # Verify the line_items in variables are JSON serializable
        assert "lineItems" in captured_variables
        line_items = captured_variables["lineItems"]
        
        # Check that all amounts are floats, not Decimals
        for item in line_items:
            plan = item.get("plan", {})
            if "appRecurringPricingDetails" in plan:
                amount = plan["appRecurringPricingDetails"]["price"]["amount"]
                assert isinstance(amount, float), f"Expected float, got {type(amount)}: {amount}"
                assert amount == 39.00
            
            if "appUsagePricingDetails" in plan:
                capped = plan["appUsagePricingDetails"]["cappedAmount"]["amount"]
                assert isinstance(capped, float), f"Expected float, got {type(capped)}: {capped}"
                assert capped == 500.00

    @pytest.mark.asyncio
    async def test_create_app_subscription_with_decimal_prices(self, test_store_id, mock_store):
        """
        Test that create_app_subscription also handles Decimal prices correctly.
        """
        # Arrange
        decimal_capped_amount = Decimal("500.00")
        
        captured_variables = {}
        
        async def mock_graphql_caller(shop_domain, access_token, query, variables=None, log_request=True):
            if variables:
                captured_variables.update(variables)
                # Verify JSON serializable
                try:
                    json.dumps(variables)
                except TypeError as e:
                    raise AssertionError(f"Variables not JSON serializable: {e}")
            
            if "GetShopInfo" in query:
                return {
                    "data": {
                        "shop": {
                            "id": "gid://shopify/Shop/123",
                            "name": "Test Store",
                            "email": "test@example.com",
                            "myshopifyDomain": "test-store.myshopify.com",
                            "plan": {
                                "displayName": "Development",
                                "partnerDevelopment": True,
                                "shopifyPlus": False
                            }
                        }
                    }
                }
            
            return {
                "data": {
                    "appSubscriptionCreate": {
                        "appSubscription": {
                            "id": "gid://shopify/AppSubscription/1234567890",
                            "name": "Yona Marketing - Growth",
                            "status": "pending",
                            "test": True,
                            "createdAt": "2024-01-15T10:30:00Z",
                            "currentPeriodEnd": "2024-02-15T10:30:00Z"
                        },
                        "confirmationUrl": "https://test-store.myshopify.com/admin/charges/confirm",
                        "userErrors": []
                    }
                }
            }

        with patch.object(ShopifyBillingService, '_make_graphql_request', side_effect=mock_graphql_caller):
            with patch('app.services.shopify_billing_service.Session') as mock_session:
                mock_session.return_value.__enter__ = MagicMock(return_value=mock_session.return_value)
                mock_session.return_value.__exit__ = MagicMock(return_value=False)
                mock_session.return_value.query.return_value.filter.return_value.first.return_value = mock_store
                
                # Act
                result = await ShopifyBillingService.create_app_subscription(
                    store_id=test_store_id,
                    plan_name="Growth",
                    plan_slug="growth",
                    capped_amount=decimal_capped_amount,  # Decimal type
                    terms="Test terms"
                )

        # Assert
        assert result["success"] is True
        
        # Verify amounts are floats
        line_items = captured_variables.get("lineItems", [])
        for item in line_items:
            plan = item.get("plan", {})
            if "appUsagePricingDetails" in plan:
                capped = plan["appUsagePricingDetails"]["cappedAmount"]["amount"]
                assert isinstance(capped, float), f"Expected float, got {type(capped)}: {capped}"

    def test_decimal_json_serialization_directly(self):
        """
        Direct test to verify the JSON serialization issue and fix.
        """
        # This would fail without the fix
        variables_with_decimal = {
            "lineItems": [{
                "plan": {
                    "appRecurringPricingDetails": {
                        "price": {
                            "amount": Decimal("29.00"),  # Decimal type
                            "currencyCode": "USD"
                        }
                    }
                }
            }]
        }
        
        # This should raise TypeError
        with pytest.raises(TypeError, match="is not JSON serializable"):
            json.dumps(variables_with_decimal)
        
        # With the fix (converting to float)
        variables_with_float = {
            "lineItems": [{
                "plan": {
                    "appRecurringPricingDetails": {
                        "price": {
                            "amount": float(Decimal("39.00")),  # Convert to float
                            "currencyCode": "USD"
                        }
                    }
                }
            }]
        }
        
        # This should work fine
        result = json.dumps(variables_with_float)
        assert "29.0" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
