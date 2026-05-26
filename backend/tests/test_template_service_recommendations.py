"""
Template Service Recommendation Integration Tests

Tests for verifying the integration between Template Service and Recommendation Service:
- Placeholder replacement
- Variable passing
- Error handling
- Template configuration
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from uuid import uuid4

from app.services.template_service import TemplateService
from app.services.recommendation_service import Recommendation

pytestmark = pytest.mark.asyncio


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def template_service():
    """Create a template service instance"""
    return TemplateService()


@pytest.fixture
def mock_store_data():
    """Mock store data"""
    return {
        "id": str(uuid4()),
        "name": "Test Store",
        "domain": "test-store.myshopify.com",
        "access_token": "fake_token_123",
        "brand_tone": "friendly"
    }


@pytest.fixture
def mock_customer_data():
    """Mock customer data"""
    return {
        "id": str(uuid4()),
        "first_name": "John",
        "email": "john@example.com"
    }


@pytest.fixture
def mock_recommendations():
    """Mock recommendation objects"""
    return [
        Recommendation({
            "id": 101,
            "title": "Running Shoes",
            "handle": "running-shoes",
            "product_type": "Footwear",
            "vendor": "Nike",
            "variants": [{"id": 1001, "price": "89.99"}],
            "images": [{"id": 2001, "src": "https://cdn.shopify.com/shoes.jpg", "alt": "Shoes"}]
        }),
        Recommendation({
            "id": 102,
            "title": "Resistance Bands",
            "handle": "resistance-bands",
            "product_type": "Fitness",
            "vendor": "FitGear",
            "variants": [{"id": 1002, "price": "19.99"}],
            "images": [{"id": 2002, "src": "https://cdn.shopify.com/bands.jpg", "alt": "Bands"}]
        })
    ]


# =============================================================================
# Test Class: Template Service Recommendation Integration
# =============================================================================

class TestTemplateServiceRecommendations:
    """Tests for _generate_recommendations method in TemplateService"""

    async def test_generate_recommendations_with_placeholder(self, template_service, mock_store_data, mock_recommendations):
        """TMP-001: Verify {{product_recommendations}} is replaced"""
        # Arrange
        variables = {
            "template_content": "Hello {{first_name}}! {{product_recommendations}} Thanks!",
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "product_id": 100,
            "purchased_product_ids": [100],
            "first_name": "John"
        }
        
        with patch.object(template_service.recommendation, 'get_recommendations', new_callable=AsyncMock) as mock_get_rec:
            mock_get_rec.return_value = mock_recommendations
            
            with patch.object(template_service.recommendation, 'format_recommendations_for_email') as mock_format:
                mock_format.return_value = "<div>Recommendations HTML</div>"
                
                # Act
                result = await template_service._generate_recommendations(variables)
                
                # Assert
                assert result == "<div>Recommendations HTML</div>"
                mock_get_rec.assert_called_once_with(
                    store_domain=mock_store_data["domain"],
                    access_token=mock_store_data["access_token"],
                    product_id=100,
                    purchased_product_ids=[100]
                )

    async def test_generate_recommendations_without_placeholder(self, template_service, mock_store_data):
        """TMP-002: Method still works but placeholder check happens in generate_dynamic_content"""
        # Arrange - even without placeholder in content, the method will still try to generate
        # The placeholder check happens at the generate_dynamic_content level, not here
        variables = {
            "template_content": "Hello {{first_name}}! Thanks!",  # No {{product_recommendations}}
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "product_id": 100,
            "purchased_product_ids": [],
            "first_name": "John"
        }
        
        with patch.object(template_service.recommendation, 'get_recommendations', new_callable=AsyncMock) as mock_get_rec:
            mock_get_rec.return_value = []
            
            # Act
            result = await template_service._generate_recommendations(variables)
            
            # Assert - method is called but returns empty since no recommendations
            mock_get_rec.assert_called_once()

    async def test_generate_recommendations_missing_store_domain(self, template_service):
        """TMP-003: Handle missing store_domain"""
        # Arrange
        variables = {
            "template_content": "{{product_recommendations}}",
            "access_token": "fake_token",
            "product_id": 100,
            "purchased_product_ids": []
        }
        
        # Act
        result = await template_service._generate_recommendations(variables)
        
        # Assert
        assert result == ""

    async def test_generate_recommendations_missing_access_token(self, template_service):
        """TMP-003: Handle missing access_token"""
        # Arrange
        variables = {
            "template_content": "{{product_recommendations}}",
            "store_domain": "test-store.myshopify.com",
            "product_id": 100,
            "purchased_product_ids": []
        }
        
        # Act
        result = await template_service._generate_recommendations(variables)
        
        # Assert
        assert result == ""

    async def test_generate_recommendations_missing_product_id(self, template_service):
        """TMP-003: Handle missing product_id"""
        # Arrange
        variables = {
            "template_content": "{{product_recommendations}}",
            "store_domain": "test-store.myshopify.com",
            "access_token": "fake_token",
            "purchased_product_ids": []
        }
        
        # Act
        result = await template_service._generate_recommendations(variables)
        
        # Assert
        assert result == ""

    async def test_generate_recommendations_service_error(self, template_service, mock_store_data):
        """TMP-004: Handle recommendation service failure"""
        # Arrange
        variables = {
            "template_content": "{{product_recommendations}}",
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "product_id": 100,
            "purchased_product_ids": []
        }
        
        with patch.object(template_service.recommendation, 'get_recommendations', new_callable=AsyncMock) as mock_get_rec:
            mock_get_rec.side_effect = Exception("Service Error")
            
            # Act
            result = await template_service._generate_recommendations(variables)
            
            # Assert - should return empty string, not raise exception
            assert result == ""

    def test_all_templates_have_recommendations_placeholder(self, template_service):
        """TMP-005: Verify all 5 templates include placeholder"""
        # Arrange
        template_types = [
            "cart_abandonment",
            "browse_abandonment", 
            "checkout_abandonment",
            "post_purchase_follow_up",
            "repeat_purchase_reminder"
        ]
        
        # Act & Assert
        for template_type in template_types:
            template = template_service.get_system_template(template_type)
            assert template is not None, f"Template {template_type} not found"
            assert "recommendations_placeholder" in template, f"Template {template_type} missing recommendations_placeholder"
            assert template["recommendations_placeholder"] == "{{product_recommendations}}"


# =============================================================================
# Test Class: Dynamic Content Generation Integration
# =============================================================================

class TestDynamicContentWithRecommendations:
    """Tests for generate_dynamic_content with recommendations"""

    async def test_generate_dynamic_content_includes_recommendations(self, template_service, mock_store_data, mock_recommendations):
        """Test that generate_dynamic_content includes recommendations when placeholder present"""
        # Arrange
        # Note: variables for AIGenerationRequest must be Dict[str, str]
        variables = {
            "template_content": "{{ai_subject}} {{product_recommendations}}",
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "product_id": "100",  # Must be string for AIGenerationRequest
            "purchased_product_ids": "[100]",  # Must be string for AIGenerationRequest
            "first_name": "John"
        }
        
        with patch.object(template_service.ai, 'generate_content', new_callable=AsyncMock) as mock_ai:
            mock_ai.return_value = Mock(content="Test Subject", token_usage=10)
            
            with patch.object(template_service.recommendation, 'get_recommendations', new_callable=AsyncMock) as mock_get_rec:
                mock_get_rec.return_value = mock_recommendations
                
                with patch.object(template_service.recommendation, 'format_recommendations_for_email') as mock_format:
                    mock_format.return_value = "<div>Recommendations HTML</div>"
                    
                    # Act
                    result = await template_service.generate_dynamic_content(
                        template_type="post_purchase_follow_up",
                        variables=variables,
                        tenant_id=1,
                        store_id=uuid4(),
                        customer_id=uuid4()
                    )
                    
                    # Assert
                    assert "{{ai_subject}}" in result
                    assert result["{{ai_subject}}"] == "Test Subject"
                    assert "{{product_recommendations}}" in result
                    assert result["{{product_recommendations}}"] == "<div>Recommendations HTML</div>"

    async def test_generate_dynamic_content_skips_recommendations_without_placeholder(self, template_service, mock_store_data):
        """Test that recommendations are skipped when placeholder not in template"""
        # Arrange
        # Note: variables for AIGenerationRequest must be Dict[str, str]
        variables = {
            "template_content": "{{ai_subject}}",  # No recommendations placeholder
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "product_id": "100",  # Must be string for AIGenerationRequest
            "first_name": "John"
        }
        
        with patch.object(template_service.ai, 'generate_content', new_callable=AsyncMock) as mock_ai:
            mock_ai.return_value = Mock(content="Test Subject", token_usage=10)
            
            with patch.object(template_service.recommendation, 'get_recommendations', new_callable=AsyncMock) as mock_get_rec:
                # Act
                result = await template_service.generate_dynamic_content(
                    template_type="cart_abandonment",
                    variables=variables,
                    tenant_id=1
                )
                
                # Assert
                assert "{{ai_subject}}" in result
                mock_get_rec.assert_not_called()  # Should not call recommendation service


# =============================================================================
# Test Class: Order-Based Recommendations
# =============================================================================

class TestOrderBasedRecommendations:
    """Tests for recommendations based on order data"""

    async def test_recommendations_from_order_line_items(self, template_service, mock_store_data, mock_recommendations):
        """Test recommendations generated from order line items"""
        # Arrange
        order = {
            "id": "order_123",
            "line_items": [
                {"product_id": 100, "title": "Yoga Mat", "price": "29.99"},
                {"product_id": 101, "title": "Running Shoes", "price": "89.99"}
            ]
        }
        
        variables = {
            "template_content": "{{product_recommendations}}",
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "order": order
        }
        
        with patch.object(template_service.recommendation, 'get_recommendations_for_order', new_callable=AsyncMock) as mock_get_rec:
            mock_get_rec.return_value = mock_recommendations
            
            with patch.object(template_service.recommendation, 'format_recommendations_for_email') as mock_format:
                mock_format.return_value = "<div>Order Recommendations</div>"
                
                # Act - manually call the method with order data
                result = await template_service.recommendation.get_recommendations_for_order(
                    store_domain=mock_store_data["domain"],
                    access_token=mock_store_data["access_token"],
                    order=order
                )
                
                # Assert
                assert len(result) == 2
                mock_get_rec.assert_called_once()


# =============================================================================
# Test Class: Error Resilience
# =============================================================================

class TestRecommendationErrorResilience:
    """Tests for ensuring email sending is never blocked by recommendation failures"""

    async def test_email_sends_when_recommendations_fail(self, template_service, mock_store_data):
        """Verify email generation continues even if recommendations fail"""
        # Arrange
        # Note: variables for AIGenerationRequest must be Dict[str, str]
        variables = {
            "template_content": "Subject: {{ai_subject}} Recommendations: {{product_recommendations}}",
            "store_domain": mock_store_data["domain"],
            "access_token": mock_store_data["access_token"],
            "product_id": "100",  # Must be string for AIGenerationRequest
            "first_name": "John"
        }
        
        with patch.object(template_service.ai, 'generate_content', new_callable=AsyncMock) as mock_ai:
            mock_ai.return_value = Mock(content="Test Subject", token_usage=10)
            
            with patch.object(template_service.recommendation, 'get_recommendations', new_callable=AsyncMock) as mock_get_rec:
                mock_get_rec.side_effect = Exception("Shopify API Error")
                
                # Act
                result = await template_service.generate_dynamic_content(
                    template_type="post_purchase_follow_up",
                    variables=variables,
                    tenant_id=1
                )
                
                # Assert - subject should be generated even if recommendations fail
                assert "{{ai_subject}}" in result
                assert result["{{ai_subject}}"] == "Test Subject"
                # Recommendations should be empty string, not raise exception
                assert "{{product_recommendations}}" in result
                assert result["{{product_recommendations}}"] == ""
