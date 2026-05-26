"""
Unit Tests for Recommendation Service

Tests the core recommendation functionality including:
- Collection ID retrieval
- Product fetching and caching
- Product filtering
- Recommendation generation
- HTML formatting
"""

import pytest
import json
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from uuid import uuid4

# Import the service
from app.services.recommendation_service import RecommendationService, Recommendation

pytestmark = pytest.mark.asyncio


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def recommendation_service():
    """Create a recommendation service instance"""
    service = RecommendationService()
    service.redis_client = None  # Disable Redis for unit tests
    return service


@pytest.fixture
def mock_shopify_product():
    """Mock Shopify product data"""
    return {
        "id": 101,
        "title": "Running Shoes",
        "handle": "running-shoes",
        "product_type": "Footwear",
        "vendor": "Nike",
        "tags": "shoes, running, sports",
        "variants": [
            {"id": 1001, "price": "89.99", "sku": "NIKE-RUN-001", "inventory_quantity": 10}
        ],
        "images": [
            {"id": 2001, "src": "https://cdn.shopify.com/shoes.jpg", "alt": "Running Shoes"}
        ]
    }


@pytest.fixture
def mock_shopify_products():
    """Mock multiple Shopify products"""
    return [
        {
            "id": 100,
            "title": "Yoga Mat",
            "handle": "yoga-mat",
            "product_type": "Fitness",
            "vendor": "YogaCo",
            "variants": [{"id": 1000, "price": "29.99"}],
            "images": [{"id": 2000, "src": "https://cdn.shopify.com/mat.jpg"}]
        },
        {
            "id": 101,
            "title": "Running Shoes",
            "handle": "running-shoes",
            "product_type": "Footwear",
            "vendor": "Nike",
            "variants": [{"id": 1001, "price": "89.99"}],
            "images": [{"id": 2001, "src": "https://cdn.shopify.com/shoes.jpg"}]
        },
        {
            "id": 102,
            "title": "Resistance Bands",
            "handle": "resistance-bands",
            "product_type": "Fitness",
            "vendor": "FitGear",
            "variants": [{"id": 1002, "price": "19.99"}],
            "images": [{"id": 2002, "src": "https://cdn.shopify.com/bands.jpg"}]
        },
        {
            "id": 103,
            "title": "Water Bottle",
            "handle": "water-bottle",
            "product_type": "Accessories",
            "vendor": "Hydro",
            "variants": [{"id": 1003, "price": "24.99"}],
            "images": [{"id": 2003, "src": "https://cdn.shopify.com/bottle.jpg"}]
        }
    ]


@pytest.fixture
def mock_store_config():
    """Mock store configuration"""
    return {
        "domain": "test-store.myshopify.com",
        "access_token": "fake_token_123"
    }


# =============================================================================
# Test Class: Collection ID Retrieval
# =============================================================================

class TestGetCollectionId:
    """Tests for _get_collection_id_for_product method"""

    async def test_get_collection_id_success(self, recommendation_service, mock_store_config):
        """REC-001: Verify collection ID retrieval for valid product"""
        # Arrange
        mock_response = {"collects": [{"id": 123, "collection_id": 456, "product_id": 100}]}
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # Act
            result = await recommendation_service._get_collection_id_for_product(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                100
            )
            
            # Assert
            assert result == 456
            mock_get.assert_called_once_with(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                "/collects.json?product_id=100"
            )

    async def test_get_collection_id_no_collections(self, recommendation_service, mock_store_config):
        """REC-002: Handle product with no collections"""
        # Arrange
        mock_response = {"collects": []}
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # Act
            result = await recommendation_service._get_collection_id_for_product(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                100
            )
            
            # Assert
            assert result is None

    async def test_get_collection_id_api_error(self, recommendation_service, mock_store_config):
        """REC-003: Handle Shopify API error"""
        # Arrange
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = Exception("API Error")
            
            # Act
            result = await recommendation_service._get_collection_id_for_product(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                100
            )
            
            # Assert
            assert result is None


# =============================================================================
# Test Class: Product Fetching
# =============================================================================

class TestGetProductsFromCollection:
    """Tests for _get_products_from_collection method"""

    async def test_get_products_from_collection_success(self, recommendation_service, mock_store_config, mock_shopify_products):
        """REC-004: Verify products fetched from collection"""
        # Arrange
        mock_response = {"products": mock_shopify_products}
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # Act
            result = await recommendation_service._get_products_from_collection(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                456
            )
            
            # Assert
            assert len(result) == 4
            assert result[0]["id"] == 100
            mock_get.assert_called_once_with(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                "/products.json?collection_id=456&limit=10"
            )

    async def test_get_products_from_collection_cache_hit(self, recommendation_service, mock_store_config, mock_shopify_products):
        """REC-005: Verify Redis cache is used when available"""
        # Arrange
        mock_redis = Mock()
        mock_redis.get.return_value = json.dumps(mock_shopify_products)
        recommendation_service.redis_client = mock_redis
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            # Act
            result = await recommendation_service._get_products_from_collection(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                456
            )
            
            # Assert
            assert len(result) == 4
            mock_redis.get.assert_called_once_with(f"collection_products:{mock_store_config['domain']}:456")
            mock_get.assert_not_called()  # Should not call Shopify API

    async def test_get_products_from_collection_cache_miss(self, recommendation_service, mock_store_config, mock_shopify_products):
        """REC-006: Verify API call when cache empty"""
        # Arrange
        mock_redis = Mock()
        mock_redis.get.return_value = None
        recommendation_service.redis_client = mock_redis
        
        mock_response = {"products": mock_shopify_products}
        
        with patch.object(recommendation_service, '_shopify_get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # Act
            result = await recommendation_service._get_products_from_collection(
                mock_store_config["domain"],
                mock_store_config["access_token"],
                456
            )
            
            # Assert
            assert len(result) == 4
            mock_get.assert_called_once()
            mock_redis.setex.assert_called_once()


# =============================================================================
# Test Class: Product Filtering
# =============================================================================

class TestFilterProducts:
    """Tests for _filter_products method"""

    def test_filter_products_excludes_purchased(self, recommendation_service, mock_shopify_products):
        """REC-007: Verify purchased products are filtered out"""
        # Arrange
        purchased_ids = [100, 101]
        
        # Act
        result = recommendation_service._filter_products(mock_shopify_products, purchased_ids)
        
        # Assert
        assert len(result) == 2
        assert all(p["id"] not in purchased_ids for p in result)
        assert result[0]["id"] == 102
        assert result[1]["id"] == 103

    def test_filter_products_empty_exclude_list(self, recommendation_service, mock_shopify_products):
        """REC-008: Handle empty exclude list"""
        # Arrange
        purchased_ids = []
        
        # Act
        result = recommendation_service._filter_products(mock_shopify_products, purchased_ids)
        
        # Assert
        assert len(result) == 4
        assert result == mock_shopify_products


# =============================================================================
# Test Class: Main Recommendation Flow
# =============================================================================

class TestGetRecommendations:
    """Tests for get_recommendations method"""

    async def test_get_recommendations_success(self, recommendation_service, mock_store_config, mock_shopify_products):
        """REC-009: End-to-end recommendation flow"""
        # Arrange
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = 456
            
            with patch.object(recommendation_service, '_get_products_from_collection', new_callable=AsyncMock) as mock_get_products:
                mock_get_products.return_value = mock_shopify_products
                
                # Act
                result = await recommendation_service.get_recommendations(
                    store_domain=mock_store_config["domain"],
                    access_token=mock_store_config["access_token"],
                    product_id=100,
                    purchased_product_ids=[100]
                )
                
                # Assert
                assert len(result) == 3  # Top 3
                assert all(isinstance(r, Recommendation) for r in result)
                assert result[0].id == 101
                assert result[1].id == 102
                assert result[2].id == 103

    async def test_get_recommendations_no_collection(self, recommendation_service, mock_store_config):
        """REC-010: Handle product without collection"""
        # Arrange
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = None
            
            # Act
            result = await recommendation_service.get_recommendations(
                store_domain=mock_store_config["domain"],
                access_token=mock_store_config["access_token"],
                product_id=100,
                purchased_product_ids=[]
            )
            
            # Assert
            assert result == []

    async def test_get_recommendations_for_order(self, recommendation_service, mock_store_config, mock_shopify_products):
        """REC-011: Get recommendations from order data"""
        # Arrange
        order = {
            "id": "order_123",
            "line_items": [
                {"product_id": 100, "title": "Yoga Mat"},
                {"product_id": 101, "title": "Running Shoes"}
            ]
        }
        
        with patch.object(recommendation_service, '_get_collection_id_for_product', new_callable=AsyncMock) as mock_get_collection:
            mock_get_collection.return_value = 456
            
            with patch.object(recommendation_service, '_get_products_from_collection', new_callable=AsyncMock) as mock_get_products:
                mock_get_products.return_value = mock_shopify_products
                
                # Act
                result = await recommendation_service.get_recommendations_for_order(
                    store_domain=mock_store_config["domain"],
                    access_token=mock_store_config["access_token"],
                    order=order
                )
                
                # Assert
                assert len(result) == 2  # 4 total - 2 purchased = 2, but max is 3
                # Should use first product (100) as basis and exclude both 100 and 101


# =============================================================================
# Test Class: HTML Formatting
# =============================================================================

class TestFormatRecommendations:
    """Tests for format_recommendations_for_email method"""

    def test_format_recommendations_for_email(self, recommendation_service, mock_store_config):
        """REC-012: Verify HTML formatting"""
        # Arrange
        recommendations = [
            Recommendation({
                "id": 101,
                "title": "Running Shoes",
                "handle": "running-shoes",
                "product_type": "Footwear",
                "vendor": "Nike",
                "variants": [{"id": 1001, "price": "89.99"}],
                "images": [{"id": 2001, "src": "https://cdn.shopify.com/shoes.jpg", "alt": "Running Shoes"}]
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
        
        # Act
        result = recommendation_service.format_recommendations_for_email(
            recommendations,
            mock_store_config["domain"]
        )
        
        # Assert
        assert "You might also like" in result
        assert "Running Shoes" in result
        assert "Resistance Bands" in result
        assert "$89.99" in result
        assert "$19.99" in result
        assert "https://test-store.myshopify.com/products/running-shoes" in result
        assert "https://cdn.shopify.com/shoes.jpg" in result
        assert "<div" in result  # HTML structure

    def test_format_recommendations_empty(self, recommendation_service, mock_store_config):
        """REC-013: Handle empty recommendations"""
        # Act
        result = recommendation_service.format_recommendations_for_email(
            [],
            mock_store_config["domain"]
        )
        
        # Assert
        assert result == ""


# =============================================================================
# Test Class: Cache Management
# =============================================================================

class TestClearCache:
    """Tests for clear_cache method"""

    def test_clear_cache_success(self, recommendation_service, mock_store_config):
        """REC-014: Verify cache clearing"""
        # Arrange
        mock_redis = Mock()
        mock_redis.delete.return_value = 1
        recommendation_service.redis_client = mock_redis
        
        # Act
        result = recommendation_service.clear_cache(
            mock_store_config["domain"],
            456
        )
        
        # Assert
        assert result is True
        mock_redis.delete.assert_called_once_with(f"collection_products:{mock_store_config['domain']}:456")

    def test_clear_cache_no_redis(self, recommendation_service, mock_store_config):
        """Test cache clearing when Redis not available"""
        # Arrange
        recommendation_service.redis_client = None
        
        # Act
        result = recommendation_service.clear_cache(
            mock_store_config["domain"],
            456
        )
        
        # Assert
        assert result is False


# =============================================================================
# Test Class: Recommendation Class
# =============================================================================

class TestRecommendationClass:
    """Tests for Recommendation data class"""

    def test_recommendation_creation(self):
        """Test Recommendation object creation"""
        # Arrange
        product_data = {
            "id": 101,
            "title": "Running Shoes",
            "handle": "running-shoes",
            "product_type": "Footwear",
            "vendor": "Nike",
            "tags": "shoes, running",
            "variants": [{"id": 1001, "price": "89.99"}],
            "images": [{"id": 2001, "src": "https://cdn.shopify.com/shoes.jpg", "alt": "Shoes"}]
        }
        
        # Act
        rec = Recommendation(product_data)
        
        # Assert
        assert rec.id == 101
        assert rec.title == "Running Shoes"
        assert rec.handle == "running-shoes"
        assert rec.price == "89.99"
        assert rec.variant_id == 1001
        assert rec.image_url == "https://cdn.shopify.com/shoes.jpg"

    def test_recommendation_to_dict(self):
        """Test Recommendation to_dict method"""
        # Arrange
        product_data = {
            "id": 101,
            "title": "Running Shoes",
            "handle": "running-shoes",
            "product_type": "Footwear",
            "vendor": "Nike",
            "variants": [{"id": 1001, "price": "89.99"}],
            "images": [{"id": 2001, "src": "https://cdn.shopify.com/shoes.jpg", "alt": "Shoes"}]
        }
        rec = Recommendation(product_data)
        
        # Act
        result = rec.to_dict()
        
        # Assert
        assert result["id"] == 101
        assert result["title"] == "Running Shoes"
        assert result["price"] == "89.99"

    def test_recommendation_missing_variants(self):
        """Test Recommendation with missing variants"""
        # Arrange
        product_data = {
            "id": 101,
            "title": "Running Shoes",
            "handle": "running-shoes",
            "variants": [],
            "images": []
        }
        
        # Act
        rec = Recommendation(product_data)
        
        # Assert
        assert rec.price == "0.00"
        assert rec.variant_id is None
        assert rec.image_url is None
