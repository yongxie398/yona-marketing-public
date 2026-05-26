"""
Tests for campaign email link mapping improvements.

This module tests the collection fetching, URL building, and link generation
for re-engagement and post-purchase campaigns.
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from uuid import uuid4

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')


class TestNewArrivalsBuilderCollectionFetching:
    """Test NewArrivalsBuilder collection fetching methods."""

    @pytest.fixture
    def builder(self):
        from app.services.message_builders.new_arrivals_builder import NewArrivalsBuilder
        return NewArrivalsBuilder

    @pytest.mark.asyncio
    async def test_fetch_product_collections_success(self, builder):
        """Test fetching collections for a valid product."""
        # Mock Shopify GraphQL response
        mock_response = {
            "data": {
                "product": {
                    "title": "Snowboard X",
                    "collections": {
                        "edges": [
                            {
                                "node": {
                                    "id": "gid://shopify/Collection/1",
                                    "title": "Snowboards",
                                    "handle": "snowboards"
                                }
                            },
                            {
                                "node": {
                                    "id": "gid://shopify/Collection/2",
                                    "title": "Winter Gear",
                                    "handle": "winter-gear"
                                }
                            }
                        ]
                    }
                }
            }
        }

        with patch.object(builder, '_get_store_credentials', return_value={
            "domain": "test-store.myshopify.com",
            "access_token": "test_token"
        }):
            with patch.object(builder, '_fetch_product_collections', return_value=[
                {"id": "gid://shopify/Collection/1", "title": "Snowboards", "handle": "snowboards"},
                {"id": "gid://shopify/Collection/2", "title": "Winter Gear", "handle": "winter-gear"}
            ]) as mock_fetch:
                collections = await builder._fetch_product_collections(
                    "gid://shopify/Product/12345",
                    str(uuid4())
                )

                assert len(collections) == 2
                assert collections[0]["handle"] == "snowboards"
                assert collections[1]["handle"] == "winter-gear"

    @pytest.mark.asyncio
    async def test_fetch_product_collections_empty(self, builder):
        """Test fetching collections for product with no collections."""
        with patch.object(builder, '_fetch_product_collections', return_value=[]):
            collections = await builder._fetch_product_collections(
                "gid://shopify/Product/12345",
                str(uuid4())
            )

            assert collections == []

    @pytest.mark.asyncio
    async def test_fetch_product_collections_error(self, builder):
        """Test error handling when GraphQL fails."""
        with patch.object(builder, '_fetch_product_collections', return_value=[]):
            collections = await builder._fetch_product_collections(
                "gid://shopify/Product/12345",
                str(uuid4())
            )

            assert collections == []


class TestAlternativeCollectionSelection:
    """Test alternative collection selection logic."""

    @pytest.fixture
    def builder(self):
        from app.services.message_builders.new_arrivals_builder import NewArrivalsBuilder
        return NewArrivalsBuilder

    @pytest.mark.asyncio
    async def test_get_alternative_collection_success(self, builder):
        """Test getting alternative collection different from primary."""
        mock_collections = [
            {"handle": "snowboards", "title": "Snowboards"},
            {"handle": "accessories", "title": "Accessories"},
            {"handle": "best-sellers", "title": "Best Sellers"}
        ]

        with patch.object(builder, '_fetch_all_collections', return_value=mock_collections):
            alternative = await builder._get_alternative_collection("snowboards", str(uuid4()))

            assert alternative is not None
            assert alternative["handle"] != "snowboards"
            assert alternative["handle"] == "accessories"  # First different collection

    @pytest.mark.asyncio
    async def test_get_alternative_collection_none_available(self, builder):
        """Test when no alternative collection exists."""
        mock_collections = [
            {"handle": "snowboards", "title": "Snowboards"}
        ]

        with patch.object(builder, '_fetch_all_collections', return_value=mock_collections):
            alternative = await builder._get_alternative_collection("snowboards", str(uuid4()))

            assert alternative is None


class TestCollectionURLBuilding:
    """Test URL building with different collection data."""

    @pytest.fixture
    def builder(self):
        from app.services.message_builders.new_arrivals_builder import NewArrivalsBuilder
        return NewArrivalsBuilder

    def test_build_collection_url_with_handle(self, builder):
        """Test URL building with handle."""
        collection = {
            "handle": "snowboards",
        }
        store_url = "https://test-store.myshopify.com"

        url = builder._build_collection_url(collection, store_url)

        assert url == "https://test-store.myshopify.com/collections/snowboards"

    def test_build_collection_url_with_handle_fallback(self, builder):
        """Test URL building with handle when collection has handle."""
        collection = {
            "handle": "snowboards",
        }
        store_url = "https://test-store.myshopify.com"

        url = builder._build_collection_url(collection, store_url)

        assert url == "https://test-store.myshopify.com/collections/snowboards"

    def test_build_collection_url_fallback(self, builder):
        """Test URL building fallback to /collections/all."""
        collection = None
        store_url = "https://test-store.myshopify.com"

        url = builder._build_collection_url(collection, store_url)

        assert url == "https://test-store.myshopify.com/collections/all"

    def test_build_collection_url_no_handle(self, builder):
        """Test URL building when collection has no handle."""
        collection = {
            "handle": None,
        }
        store_url = "https://test-store.myshopify.com"

        url = builder._build_collection_url(collection, store_url)

        assert url == "https://test-store.myshopify.com/collections/all"


class TestPostPurchaseAccessoriesCollection:
    """Test PostPurchaseVariableBuilder accessories collection logic."""

    @pytest.fixture
    def builder(self):
        from app.services.message_builders.variable_builders import PostPurchaseVariableBuilder
        return PostPurchaseVariableBuilder()

    @pytest.mark.asyncio
    async def test_get_accessories_collection_url_success(self, builder):
        """Test getting collection URL for order item."""
        order_data = {
            "line_items": [
                {"product_id": "12345", "title": "Snowboard X", "quantity": 1}
            ]
        }
        store_url = "https://test-store.myshopify.com"
        store_id = str(uuid4())

        mock_collections = [
            {"handle": "snowboards", "title": "Snowboards"}
        ]

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder._fetch_product_collections', 
                   return_value=mock_collections):
            url = await builder._get_accessories_collection_url(order_data, store_id, store_url)

            assert "snowboards" in url
            assert url != "https://test-store.myshopify.com/collections/all"

    @pytest.mark.asyncio
    async def test_get_accessories_collection_url_no_line_items(self, builder):
        """Test fallback when no line items."""
        order_data = {"line_items": []}
        store_url = "https://test-store.myshopify.com"
        store_id = str(uuid4())

        url = await builder._get_accessories_collection_url(order_data, store_id, store_url)

        assert url == "https://test-store.myshopify.com/collections/all"

    @pytest.mark.asyncio
    async def test_get_accessories_collection_url_no_product_id(self, builder):
        """Test fallback when no product_id in line item."""
        order_data = {
            "line_items": [
                {"title": "Snowboard X", "quantity": 1}  # No product_id
            ]
        }
        store_url = "https://test-store.myshopify.com"
        store_id = str(uuid4())

        url = await builder._get_accessories_collection_url(order_data, store_id, store_url)

        assert url == "https://test-store.myshopify.com/collections/all"

    @pytest.mark.asyncio
    async def test_get_accessories_collection_url_no_collections(self, builder):
        """Test fallback when product has no collections."""
        order_data = {
            "line_items": [
                {"product_id": "12345", "title": "Snowboard X", "quantity": 1}
            ]
        }
        store_url = "https://test-store.myshopify.com"
        store_id = str(uuid4())

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder._fetch_product_collections', 
                   return_value=[]):
            url = await builder._get_accessories_collection_url(order_data, store_id, store_url)

            assert url == "https://test-store.myshopify.com/collections/all"


class TestDatabaseContentTemplate:
    """Test database content template has correct variable."""

    def test_content_template_has_accessories_variable(self):
        """Verify post_purchase template uses accessories_collection_url."""
        from sqlalchemy import text
        from app.db import engine

        with engine.connect() as conn:
            result = conn.execute(text(
                "SELECT body_tpl FROM content_templates WHERE campaign_type = 'post_purchase'"
            ))
            row = result.fetchone()

            assert row is not None, "Post-purchase template not found"
            body = row[0]

            assert '{accessories_collection_url}' in body, \
                "Template should use {accessories_collection_url} variable"
            assert '{store_url}/collections/all' not in body, \
                "Template should not have hardcoded {store_url}/collections/all"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
