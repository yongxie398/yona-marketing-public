"""
Recommendation Engine Edge Cases & Error Handling Tests

Tests for boundary conditions, error scenarios, and unusual inputs:
- Products without collections
- Empty collections
- All products already purchased
- Missing product data (images, prices)
- Special characters and long titles
- Malformed API responses
"""

import pytest
import json
from unittest.mock import Mock, patch, AsyncMock

from app.services.recommendation_service import RecommendationService, Recommendation

pytestmark = pytest.mark.asyncio


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def recommendation_service():
    """Create a recommendation service instance"""
    service = RecommendationService()
    service.redis_client = None
    return service


@pytest.fixture
def mock_store_config():
    """Mock store configuration"""
    return {
        "domain": "test-store.myshopify.com",
        "access_token": "fake_token_123"
    }


# =============================================================================
# Edge Cases: Collection Scenarios
# =============================================================================

class TestCollectionEdgeCases:
    """EDGE-001 to EDGE-004: Collection-related edge cases"""

    async def test_product_not_in_any_collection(self, recommendation_service, mock_store_config):
        """EDGE-001: Product exists but has no collections"""
        # Arrange
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = {"collects": []}  # No collections
            
            # Act
            result = await recommendation_service.get_recommendations(
                store_domain=mock_store_config["domain"],
                access_token=mock_store_config["access_token"],
                product_id=100,
                purchased_product_ids=[]
            )
            
            # Assert
            assert result == []

    async def test_collection_has_no_products(self, recommendation_service, mock_store_config):
        """EDGE-002: Collection exists but is empty"""
        # Arrange
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = 456
            
            with patch.object(recommendation_service, '_get_products_from_collection', new_callable=AsyncMock) as mock_get_products:
                mock_get_products.return_value = []  # Empty collection
                
                # Act
                result = await recommendation_service.get_recommendations(
                    store_domain=mock_store_config["domain"],
                    access_token=mock_store_config["access_token"],
                    product_id=100,
                    purchased_product_ids=[]
                )
                
                # Assert
                assert result == []

    async def test_all_products_already_purchased(self, recommendation_service, mock_store_config):
        """EDGE-003: All collection products in purchased list"""
        # Arrange
        products = [
            {"id": 100, "title": "Product A", "handle": "product-a", "variants": [{"price": "10.00"}], "images": []},
            {"id": 101, "title": "Product B", "handle": "product-b", "variants": [{"price": "20.00"}], "images": []}
        ]
        
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = 456
            
            with patch.object(recommendation_service, '_get_products_from_collection', new_callable=AsyncMock) as mock_get_products:
                mock_get_products.return_value = products
                
                # Act - mark all products as purchased
                result = await recommendation_service.get_recommendations(
                    store_domain=mock_store_config["domain"],
                    access_token=mock_store_config["access_token"],
                    product_id=100,
                    purchased_product_ids=[100, 101]  # All products purchased
                )
                
                # Assert
                assert result == []

    async def test_single_product_in_collection(self, recommendation_service, mock_store_config):
        """EDGE-004: Only one product in collection (the purchased one)"""
        # Arrange
        products = [
            {"id": 100, "title": "Only Product", "handle": "only-product", "variants": [{"price": "10.00"}], "images": []}
        ]
        
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = 456
            
            with patch.object(recommendation_service, '_get_products_from_collection', new_callable=AsyncMock) as mock_get_products:
                mock_get_products.return_value = products
                
                # Act
                result = await recommendation_service.get_recommendations(
                    store_domain=mock_store_config["domain"],
                    access_token=mock_store_config["access_token"],
                    product_id=100,
                    purchased_product_ids=[100]  # The only product is purchased
                )
                
                # Assert
                assert result == []


# =============================================================================
# Edge Cases: Invalid Product IDs
# =============================================================================

class TestInvalidProductCases:
    """EDGE-005: Invalid product scenarios"""

    async def test_invalid_product_id(self, recommendation_service, mock_store_config):
        """EDGE-005: Product ID doesn't exist in Shopify"""
        # Arrange
        from httpx import HTTPStatusError
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            # Simulate 404 error
            mock_get.side_effect = HTTPStatusError(
                "Not Found",
                request=Mock(),
                response=Mock(status_code=404)
            )
            
            # Act
            result = await recommendation_service.get_recommendations(
                store_domain=mock_store_config["domain"],
                access_token=mock_store_config["access_token"],
                product_id=999999,  # Non-existent product
                purchased_product_ids=[]
            )
            
            # Assert
            assert result == []


# =============================================================================
# Edge Cases: Malformed API Responses
# =============================================================================

class TestMalformedResponses:
    """EDGE-006: Malformed API response handling"""

    async def test_malformed_shopify_response_missing_collects(self, recommendation_service, mock_store_config):
        """EDGE-006: Response missing 'collects' key"""
        # Arrange
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = {}  # Missing 'collects' key
            
            # Act
            result = await recommendation_service._get_collection_id_for_product(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                100
            )
            
            # Assert
            assert result is None

    async def test_malformed_shopify_response_missing_products(self, recommendation_service, mock_store_config):
        """EDGE-006: Response missing 'products' key"""
        # Arrange
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = {}  # Missing 'products' key
            
            # Act
            result = await recommendation_service._get_products_from_collection(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                456
            )
            
            # Assert
            assert result == []

    async def test_malformed_product_data(self, recommendation_service, mock_store_config):
        """EDGE-006: Product data with unexpected structure"""
        # Arrange - products with missing fields
        products = [
            {"id": 100},  # Missing title, handle, variants, images
            {"id": 101, "title": "Product B"},  # Partial data
        ]
        
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = 456
            
            with patch.object(recommendation_service, '_get_products_from_collection', new_callable=AsyncMock) as mock_get_products:
                mock_get_products.return_value = products
                
                # Act
                result = await recommendation_service.get_recommendations(
                    store_domain=mock_store_config["domain"],
                    access_token=mock_store_config["access_token"],
                    product_id=100,
                    purchased_product_ids=[]
                )
                
                # Assert - should handle gracefully
                assert len(result) == 2
                assert result[0].title == ""  # Default for missing title
                assert result[0].price == "0.00"  # Default for missing price


# =============================================================================
# Edge Cases: Missing Product Data
# =============================================================================

class TestMissingProductData:
    """EDGE-007 to EDGE-008: Missing images and prices"""

    def test_product_without_images(self, recommendation_service):
        """EDGE-007: Products missing image data"""
        # Arrange
        product_data = {
            "id": 100,
            "title": "No Image Product",
            "handle": "no-image",
            "variants": [{"id": 1000, "price": "10.00"}],
            "images": []  # No images
        }
        
        # Act
        rec = Recommendation(product_data)
        html = recommendation_service.format_recommendations_for_email([rec], "test-store.myshopify.com")
        
        # Assert
        assert rec.image_url is None
        assert "No Image" in html or "placeholder" in html.lower()

    def test_product_without_price(self, recommendation_service):
        """EDGE-008: Products missing price data"""
        # Arrange
        product_data = {
            "id": 100,
            "title": "No Price Product",
            "handle": "no-price",
            "variants": [],  # No variants = no price
            "images": [{"id": 2000, "src": "https://example.com/image.jpg"}]
        }
        
        # Act
        rec = Recommendation(product_data)
        html = recommendation_service.format_recommendations_for_email([rec], "test-store.myshopify.com")
        
        # Assert
        assert rec.price == "0.00"
        assert "$0.00" in html

    def test_product_with_null_variants(self, recommendation_service):
        """Test product with null variants field"""
        # Arrange
        product_data = {
            "id": 100,
            "title": "Null Variants",
            "handle": "null-variants",
            "variants": None,
            "images": []
        }
        
        # Act
        rec = Recommendation(product_data)
        
        # Assert
        assert rec.price == "0.00"
        assert rec.variant_id is None


# =============================================================================
# Edge Cases: Special Characters and Long Titles
# =============================================================================

class TestSpecialCharactersAndLongTitles:
    """EDGE-009 to EDGE-010: Special characters and long titles"""

    def test_special_characters_in_product_title(self, recommendation_service):
        """EDGE-009: Products with HTML special chars"""
        # Arrange
        product_data = {
            "id": 100,
            "title": "Product <script>alert('xss')</script> & More",
            "handle": "special-chars",
            "variants": [{"id": 1000, "price": "10.00"}],
            "images": [{"id": 2000, "src": "https://example.com/image.jpg", "alt": "Image <b>bold</b>"}]
        }
        
        # Act
        rec = Recommendation(product_data)
        html = recommendation_service.format_recommendations_for_email([rec], "test-store.myshopify.com")
        
        # Assert - should be properly escaped or handled
        assert "<script>" not in html or "&lt;script&gt;" in html  # Should be escaped

    def test_very_long_product_title(self, recommendation_service):
        """EDGE-010: Product title > 100 chars"""
        # Arrange
        long_title = "A" * 200  # 200 character title
        product_data = {
            "id": 100,
            "title": long_title,
            "handle": "long-title",
            "variants": [{"id": 1000, "price": "10.00"}],
            "images": [{"id": 2000, "src": "https://example.com/image.jpg"}]
        }
        
        # Act
        rec = Recommendation(product_data)
        html = recommendation_service.format_recommendations_for_email([rec], "test-store.myshopify.com")
        
        # Assert - should handle without breaking HTML
        assert "A" * 50 in html  # At least part of title present
        assert "<div" in html  # HTML structure intact

    def test_unicode_characters_in_title(self, recommendation_service):
        """Test products with unicode/emojis in title"""
        # Arrange
        product_data = {
            "id": 100,
            "title": "Running Shoes 🏃‍♂️ Élite Français 日本語",
            "handle": "unicode-product",
            "variants": [{"id": 1000, "price": "99.99"}],
            "images": [{"id": 2000, "src": "https://example.com/image.jpg"}]
        }
        
        # Act
        rec = Recommendation(product_data)
        html = recommendation_service.format_recommendations_for_email([rec], "test-store.myshopify.com")
        
        # Assert
        assert "Running Shoes" in html
        assert "$99.99" in html


# =============================================================================
# Edge Cases: Order Data Variations
# =============================================================================

class TestOrderDataVariations:
    """Edge cases with order data"""

    async def test_order_with_no_line_items(self, recommendation_service, mock_store_config):
        """Test order with empty line_items"""
        # Arrange
        order = {
            "id": "order_123",
            "line_items": []
        }
        
        # Act
        result = await recommendation_service.get_recommendations_for_order(
            store_domain=mock_store_config["domain"],
            access_token=mock_store_config["access_token"],
            order=order
        )
        
        # Assert
        assert result == []

    async def test_order_with_missing_product_ids(self, recommendation_service, mock_store_config):
        """Test order where line items have no product_id"""
        # Arrange
        order = {
            "id": "order_123",
            "line_items": [
                {"title": "Product without ID", "price": "10.00"}  # No product_id
            ]
        }
        
        # Act
        result = await recommendation_service.get_recommendations_for_order(
            store_domain=mock_store_config["domain"],
            access_token=mock_store_config["access_token"],
            order=order
        )
        
        # Assert
        assert result == []

    async def test_order_with_null_line_items(self, recommendation_service, mock_store_config):
        """Test order with null line_items"""
        # Arrange
        order = {
            "id": "order_123",
            "line_items": None
        }
        
        # Act
        result = await recommendation_service.get_recommendations_for_order(
            store_domain=mock_store_config["domain"],
            access_token=mock_store_config["access_token"],
            order=order
        )
        
        # Assert
        assert result == []


# =============================================================================
# Edge Cases: Redis Cache Issues
# =============================================================================

class TestRedisCacheEdgeCases:
    """Edge cases with Redis cache"""

    async def test_corrupted_cache_data(self, recommendation_service, mock_store_config):
        """Test handling of corrupted JSON in cache"""
        # Arrange
        mock_redis = Mock()
        mock_redis.get.return_value = "invalid json {["  # Corrupted data
        recommendation_service.redis_client = mock_redis
        
        mock_response = {"products": [{"id": 100, "title": "Product", "handle": "product", "variants": [], "images": []}]}
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # Act
            result = await recommendation_service._get_products_from_collection(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                456
            )
            
            # Assert - should fall back to API call
            assert len(result) == 1
            mock_get.assert_called_once()

    async def test_redis_timeout(self, recommendation_service, mock_store_config):
        """Test handling of Redis timeout"""
        # Arrange
        mock_redis = Mock()
        mock_redis.get.side_effect = Exception("Connection timeout")
        recommendation_service.redis_client = mock_redis
        
        mock_response = {"products": [{"id": 100, "title": "Product", "handle": "product", "variants": [], "images": []}]}
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # Act
            result = await recommendation_service._get_products_from_collection(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                456
            )
            
            # Assert - should fall back to API call
            assert len(result) == 1


# =============================================================================
# Edge Cases: Network and API Failures
# =============================================================================

class TestNetworkAndAPIFailures:
    """Network and API failure scenarios"""

    async def test_shopify_timeout(self, recommendation_service, mock_store_config):
        """Test handling of Shopify API timeout"""
        # Arrange
        import httpx
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.TimeoutException("Request timed out")
            
            # Act
            result = await recommendation_service.get_recommendations(
                store_domain=mock_store_config["domain"],
                access_token=mock_store_config["access_token"],
                product_id=100,
                purchased_product_ids=[]
            )
            
            # Assert
            assert result == []

    async def test_shopify_rate_limit(self, recommendation_service, mock_store_config):
        """Test handling of Shopify rate limit (429)"""
        # Arrange
        import httpx
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.HTTPStatusError(
                "Rate Limited",
                request=Mock(),
                response=Mock(status_code=429)
            )
            
            # Act
            result = await recommendation_service.get_recommendations(
                store_domain=mock_store_config["domain"],
                access_token=mock_store_config["access_token"],
                product_id=100,
                purchased_product_ids=[]
            )
            
            # Assert
            assert result == []

    async def test_shopify_server_error(self, recommendation_service, mock_store_config):
        """Test handling of Shopify 500 error"""
        # Arrange
        import httpx
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.HTTPStatusError(
                "Server Error",
                request=Mock(),
                response=Mock(status_code=500)
            )
            
            # Act
            result = await recommendation_service.get_recommendations(
                store_domain=mock_store_config["domain"],
                access_token=mock_store_config["access_token"],
                product_id=100,
                purchased_product_ids=[]
            )
            
            # Assert
            assert result == []
