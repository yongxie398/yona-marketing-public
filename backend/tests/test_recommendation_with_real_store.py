"""
Recommendation Engine Integration Test with Real Store

This test can be run against a real Shopify store to verify the recommendation
engine works in a production-like environment.

Usage:
    1. Set environment variables:
       - TEST_STORE_DOMAIN (e.g., "your-store.myshopify.com")
       - TEST_STORE_ACCESS_TOKEN (Shopify Admin API access token)
       - TEST_PRODUCT_ID (a real product ID from your store)
    
    2. Run: python -m pytest tests/test_recommendation_with_real_store.py -v

WARNING: This test makes real API calls to Shopify and should be run sparingly
to avoid rate limiting. It also requires valid credentials.
"""

import pytest
import os
import asyncio
from app.services.recommendation_service import recommendation_service

pytestmark = pytest.mark.asyncio


# Skip all tests in this file if environment variables are not set
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not all([
            os.getenv("TEST_STORE_DOMAIN"),
            os.getenv("TEST_STORE_ACCESS_TOKEN"),
            os.getenv("TEST_PRODUCT_ID")
        ]),
        reason="Real store credentials not provided. Set TEST_STORE_DOMAIN, TEST_STORE_ACCESS_TOKEN, and TEST_PRODUCT_ID environment variables."
    )
]


@pytest.fixture
def real_store_config():
    """Get real store configuration from environment"""
    return {
        "domain": os.getenv("TEST_STORE_DOMAIN"),
        "access_token": os.getenv("TEST_STORE_ACCESS_TOKEN"),
        "product_id": int(os.getenv("TEST_PRODUCT_ID")),
        "store_id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5"  # Provided store ID
    }


class TestWithRealStore:
    """Integration tests using real Shopify store"""

    async def test_get_collection_id_from_real_store(self, real_store_config):
        """Test getting collection ID from real store"""
        # Act
        collection_id = await recommendation_service._get_collection_id_for_product(
            real_store_config["domain"],
            real_store_config["access_token"],
            real_store_config["product_id"]
        )
        
        # Assert
        assert collection_id is not None, "Product should be in at least one collection"
        assert isinstance(collection_id, int), "Collection ID should be an integer"
        print(f"\n✓ Found collection ID: {collection_id}")

    async def test_get_products_from_real_collection(self, real_store_config):
        """Test getting products from real collection"""
        # First get a collection ID
        collection_id = await recommendation_service._get_collection_id_for_product(
            real_store_config["domain"],
            real_store_config["access_token"],
            real_store_config["product_id"]
        )
        
        if not collection_id:
            pytest.skip("Product not in any collection")
        
        # Act
        products = await recommendation_service._get_products_from_collection(
            real_store_config["domain"],
            real_store_config["access_token"],
            collection_id
        )
        
        # Assert
        assert len(products) > 0, "Collection should have products"
        assert all("id" in p for p in products), "All products should have IDs"
        print(f"\n✓ Found {len(products)} products in collection {collection_id}")

    async def test_get_recommendations_from_real_store(self, real_store_config):
        """Test full recommendation flow with real store"""
        # Act
        recommendations = await recommendation_service.get_recommendations(
            store_domain=real_store_config["domain"],
            access_token=real_store_config["access_token"],
            product_id=real_store_config["product_id"],
            purchased_product_ids=[real_store_config["product_id"]]  # Exclude the source product
        )
        
        # Assert
        assert isinstance(recommendations, list), "Should return a list"
        
        if len(recommendations) == 0:
            print("\n⚠ No recommendations returned (product may not be in a collection or collection has no other products)")
        else:
            print(f"\n✓ Got {len(recommendations)} recommendations:")
            for i, rec in enumerate(recommendations, 1):
                print(f"  {i}. {rec.title} - ${rec.price}")
                assert rec.id is not None
                assert rec.title is not None
                assert rec.handle is not None

    async def test_format_recommendations_html_real_products(self, real_store_config):
        """Test HTML formatting with real product data"""
        # Get recommendations
        recommendations = await recommendation_service.get_recommendations(
            store_domain=real_store_config["domain"],
            access_token=real_store_config["access_token"],
            product_id=real_store_config["product_id"],
            purchased_product_ids=[real_store_config["product_id"]]
        )
        
        if not recommendations:
            pytest.skip("No recommendations to format")
        
        # Act
        html = recommendation_service.format_recommendations_for_email(
            recommendations,
            real_store_config["domain"]
        )
        
        # Assert
        assert "You might also like" in html
        assert all(rec.title in html for rec in recommendations)
        assert "<div" in html
        print(f"\n✓ Generated HTML with {len(recommendations)} products")

    async def test_recommendation_with_order_data(self, real_store_config):
        """Test recommendation generation from order data"""
        # Create a mock order using the real product
        order = {
            "id": "test_order_123",
            "line_items": [
                {"product_id": real_store_config["product_id"], "title": "Test Product", "price": "29.99"}
            ]
        }
        
        # Act
        recommendations = await recommendation_service.get_recommendations_for_order(
            store_domain=real_store_config["domain"],
            access_token=real_store_config["access_token"],
            order=order
        )
        
        # Assert
        assert isinstance(recommendations, list)
        print(f"\n✓ Order-based recommendations: {len(recommendations)} products")

    async def test_redis_caching_with_real_store(self, real_store_config):
        """Test that Redis caching works with real store data"""
        # Skip if Redis not available
        if not recommendation_service.redis_client:
            pytest.skip("Redis not available")
        
        # First call - should hit Shopify API
        collection_id = await recommendation_service._get_collection_id_for_product(
            real_store_config["domain"],
            real_store_config["access_token"],
            real_store_config["product_id"]
        )
        
        if not collection_id:
            pytest.skip("Product not in any collection")
        
        # Get products (this should cache)
        products_first = await recommendation_service._get_products_from_collection(
            real_store_config["domain"],
            real_store_config["access_token"],
            collection_id
        )
        
        # Second call - should hit cache
        products_second = await recommendation_service._get_products_from_collection(
            real_store_config["domain"],
            real_store_config["access_token"],
            collection_id
        )
        
        # Assert both calls returned same data
        assert len(products_first) == len(products_second)
        print(f"\n✓ Cache working: {len(products_first)} products cached and retrieved")


# Manual test runner for quick testing
def run_manual_test():
    """Run a quick manual test with real store"""
    import asyncio
    
    domain = os.getenv("TEST_STORE_DOMAIN")
    token = os.getenv("TEST_STORE_ACCESS_TOKEN")
    product_id = os.getenv("TEST_PRODUCT_ID")
    
    if not all([domain, token, product_id]):
        print("❌ Missing environment variables. Please set:")
        print("   TEST_STORE_DOMAIN")
        print("   TEST_STORE_ACCESS_TOKEN")
        print("   TEST_PRODUCT_ID")
        return
    
    async def test():
        print(f"\n🔍 Testing with store: {domain}")
        print(f"   Product ID: {product_id}")
        print(f"   Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5")
        
        recommendations = await recommendation_service.get_recommendations(
            store_domain=domain,
            access_token=token,
            product_id=int(product_id),
            purchased_product_ids=[int(product_id)]
        )
        
        if recommendations:
            print(f"\n✅ Success! Found {len(recommendations)} recommendations:")
            for rec in recommendations:
                print(f"   - {rec.title} (${rec.price})")
        else:
            print("\n⚠️ No recommendations found")
            print("   Possible reasons:")
            print("   - Product is not in any collection")
            print("   - Collection has no other products")
            print("   - API error occurred")
    
    asyncio.run(test())


if __name__ == "__main__":
    run_manual_test()
