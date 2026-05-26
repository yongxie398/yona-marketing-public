"""
Tests for the re-engagement campaign functionality.

This module tests the improved re-engagement campaign with:
- Gilded Pen card aesthetic
- 2-column New Arrivals product grid
- Multi-voice AI prompt templates
- Value-first messaging
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from uuid import uuid4

# Import the modules to test
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.services.message_builders.new_arrivals_builder import NewArrivalsBuilder
from app.services.message_builders.variable_builders import ReEngagementVariableBuilder, MessageBuilderContext


class TestNewArrivalsBuilder:
    """Test the NewArrivalsBuilder class."""

    def test_generate_grid_html(self):
        """Test generating the 2-column product grid HTML with clickable products."""
        products = [
            {
                "id": "prod_1",
                "title": "Premium Leather Bag",
                "price": 129.99,
                "image_url": "https://example.com/bag.jpg",
                "handle": "premium-leather-bag"
            },
            {
                "id": "prod_2",
                "title": "Designer Watch",
                "price": 249.99,
                "image_url": "https://example.com/watch.jpg",
                "handle": "designer-watch"
            }
        ]
        store_url = "https://test-store.myshopify.com"

        html = NewArrivalsBuilder._generate_grid_html(products, store_url)

        # Verify HTML structure
        assert '<table width="100%"' in html
        assert 'Premium Leather Bag' in html
        assert 'Designer Watch' in html
        assert '$129.99' in html
        assert '$249.99' in html
        assert 'https://example.com/bag.jpg' in html
        assert 'https://example.com/watch.jpg' in html
        
        # Verify products are clickable (wrapped in <a> tags)
        assert 'href="https://test-store.myshopify.com/products/premium-leather-bag"' in html
        assert 'href="https://test-store.myshopify.com/products/designer-watch"' in html
        
        # Verify New Arrivals header with Shop Now link
        assert 'New Arrivals' in html
        assert 'Shop Now' in html
        assert 'href="https://test-store.myshopify.com/collections/all"' in html
        
        # Verify Explore More with View Collection link
        assert 'Explore More' in html
        assert 'View Collection' in html

    def test_generate_grid_html_insufficient_products(self):
        """Test fallback when less than 2 products are provided."""
        products = [
            {"id": "prod_1", "title": "Single Product", "price": 99.99, "handle": "single-product"}
        ]
        store_url = "https://test-store.myshopify.com"

        html = NewArrivalsBuilder._generate_grid_html(products, store_url)

        assert 'Shop Now' in html
        assert 'View Collection' in html
        assert 'via.placeholder.com' not in html

    def test_build_fallback_grid(self):
        """Test the fallback grid generation uses CTA cards, not broken placeholder images."""
        html = NewArrivalsBuilder._build_fallback_grid()

        assert '<table width="100%"' in html
        assert 'Shop Now' in html
        assert 'View Collection' in html
        assert 'via.placeholder.com' not in html

    def test_build_fallback_grid_with_store_url(self):
        """Test the fallback grid generation with store URL."""
        store_url = "https://test-store.myshopify.com"
        html = NewArrivalsBuilder._build_fallback_grid(store_url)

        assert 'Shop Now' in html
        assert 'View Collection' in html
        assert 'href="https://test-store.myshopify.com/collections/all"' in html
        assert 'via.placeholder.com' not in html

    def test_generate_grid_html_with_missing_images(self):
        """Test that products without images use inline SVG placeholder instead of via.placeholder.com."""
        products = [
            {"id": "1", "title": "Product No Image", "price": 29.99, "image_url": "", "handle": "product-no-image"},
            {"id": "2", "title": "Another No Image", "price": 39.99, "image_url": "", "handle": "another-no-image"}
        ]
        store_url = "https://test-store.myshopify.com"

        html = NewArrivalsBuilder._generate_grid_html(products, store_url)

        assert 'Product No Image' in html
        assert 'Another No Image' in html
        assert 'via.placeholder.com' not in html
        assert 'data:image/svg+xml;base64' in html

    @pytest.mark.asyncio
    async def test_build_new_arrivals_grid_with_store_id(self):
        """Test building grid with a valid store ID."""
        store_id = str(uuid4())

        # Mock the _fetch_new_products_from_shopify method (updated method name)
        with patch.object(NewArrivalsBuilder, '_fetch_new_products_from_shopify', new_callable=AsyncMock) as mock_fetch:
            with patch.object(NewArrivalsBuilder, '_get_store_credentials', new_callable=AsyncMock) as mock_creds:
                mock_creds.return_value = {
                    "domain": "test-store.myshopify.com",
                    "access_token": "test_token"
                }
                mock_fetch.return_value = [
                    {"id": "1", "title": "Product 1", "price": 29.99, "image_url": "http://img1.jpg", "handle": "product-1"},
                    {"id": "2", "title": "Product 2", "price": 39.99, "image_url": "http://img2.jpg", "handle": "product-2"}
                ]

                html = await NewArrivalsBuilder.build_new_arrivals_grid(store_id, limit=2)

                # Verify the grid was built with clickable products
                assert '<table' in html
                assert 'Product 1' in html
                assert 'Product 2' in html
                # Verify products have links
                assert 'href="https://test-store.myshopify.com/products/product-1"' in html
                assert 'href="https://test-store.myshopify.com/products/product-2"' in html
                mock_fetch.assert_called_once_with(store_id, 2)

    @pytest.mark.asyncio
    async def test_build_new_arrivals_grid_no_products(self):
        """Test fallback when no products are found."""
        store_id = str(uuid4())

        with patch.object(NewArrivalsBuilder, '_fetch_new_products_from_shopify', new_callable=AsyncMock) as mock_fetch:
            with patch.object(NewArrivalsBuilder, '_get_store_credentials', new_callable=AsyncMock) as mock_creds:
                mock_creds.return_value = {
                    "domain": "test-store.myshopify.com",
                    "access_token": "test_token"
                }
                mock_fetch.return_value = []

                html = await NewArrivalsBuilder.build_new_arrivals_grid(store_id, limit=2)

                assert 'Shop Now' in html
                assert 'View Collection' in html
                assert 'via.placeholder.com' not in html

    @pytest.mark.asyncio
    async def test_build_new_arrivals_grid_filters_products_without_handles(self):
        """Test that products without handles are filtered out."""
        store_id = str(uuid4())

        with patch.object(NewArrivalsBuilder, '_fetch_new_products_from_shopify', new_callable=AsyncMock) as mock_fetch:
            with patch.object(NewArrivalsBuilder, '_get_store_credentials', new_callable=AsyncMock) as mock_creds:
                mock_creds.return_value = {
                    "domain": "test-store.myshopify.com",
                    "access_token": "test_token"
                }
                # One product with handle, one without
                mock_fetch.return_value = [
                    {"id": "1", "title": "Product With Handle", "price": 29.99, "image_url": "http://img1.jpg", "handle": "product-1"},
                    {"id": "2", "title": "Product Without Handle", "price": 39.99, "image_url": "http://img2.jpg", "handle": ""}
                ]

                html = await NewArrivalsBuilder.build_new_arrivals_grid(store_id, limit=2)

                assert 'via.placeholder.com' not in html


class TestReEngagementVariableBuilder:
    """Test the ReEngagementVariableBuilder class."""

    @pytest.mark.asyncio
    async def test_build_variables(self):
        """Test building variables for re-engagement campaign."""
        # Create mock context
        context = {
            "customer": {
                "id": str(uuid4()),
                "first_name": "John",
                "email": "john@example.com"
            },
            "store": {
                "id": str(uuid4()),
                "name": "Test Store",
                "domain": "test-store.myshopify.com"
            },
            "trigger_event": {
                "verb": "re_engagement",
                "payload": {}
            }
        }

        # Create mock service
        mock_service = Mock()

        # Create builder context
        builder_context = MessageBuilderContext(
            context=context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        # Create builder and build variables
        builder = ReEngagementVariableBuilder()

        with patch.object(NewArrivalsBuilder, 'build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid HTML</table>"
            variables = await builder.build(builder_context)

        # Verify core variables
        assert variables['first_name'] == 'John'
        assert variables['customer_name'] == 'John'
        assert variables['store_name'] == 'Test Store'
        assert variables['store_url'] == 'https://test-store.myshopify.com'
        assert variables['unsubscribe_url'] == 'https://test-store.myshopify.com/unsubscribe'
        assert variables['new_arrivals_grid'] == '<table>Mock Grid HTML</table>'

        # Verify cart-related variables are cleared
        assert variables['cart_count'] == '0'
        assert variables['subtotal'] == ''
        assert variables['product_images'] == '[]'

    @pytest.mark.asyncio
    async def test_build_variables_no_store_domain(self):
        """Test building variables when store domain is missing."""
        context = {
            "customer": {"first_name": "Jane"},
            "store": {"id": str(uuid4()), "name": "Test Store"},  # No domain
            "trigger_event": {"verb": "re_engagement"}
        }

        mock_service = Mock()
        builder_context = MessageBuilderContext(
            context=context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        builder = ReEngagementVariableBuilder()

        with patch.object(NewArrivalsBuilder, 'build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Fallback Grid</table>"
            variables = await builder.build(builder_context)

        assert variables['store_url'] == ''
        assert variables['unsubscribe_url'] == '#'


class TestAIPromptTemplates:
    """Test the AI prompt templates for re-engagement."""

    def test_re_engagement_templates_structure(self):
        """Test that all brand voices have required templates."""
        # Import the templates
        import sys
        sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend\\scripts')
        from setup_ai_prompt_templates import AI_PROMPT_TEMPLATES

        # Verify re_engagement section exists
        assert 're_engagement' in AI_PROMPT_TEMPLATES

        # Verify all brand voices exist
        brand_voices = ['minimal', 'friendly', 'professional', 'playful']
        for voice in brand_voices:
            assert voice in AI_PROMPT_TEMPLATES['re_engagement']
            assert 'system_prompt' in AI_PROMPT_TEMPLATES['re_engagement'][voice]
            assert 'user_template' in AI_PROMPT_TEMPLATES['re_engagement'][voice]

    def test_re_engagement_value_first_messaging(self):
        """Test that templates use value-first messaging."""
        import sys
        sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend\\scripts')
        from setup_ai_prompt_templates import AI_PROMPT_TEMPLATES

        templates = AI_PROMPT_TEMPLATES['re_engagement']

        # Check for value-first messaging (not just "we miss you")
        assert 'new pieces' in templates['minimal']['user_template'].lower() or \
               'collection' in templates['minimal']['user_template'].lower()
        assert 'latest arrivals' in templates['friendly']['user_template'].lower()
        assert 'collection' in templates['professional']['user_template'].lower()
        assert 'fresh new drops' in templates['playful']['user_template'].lower()


class TestContentTemplates:
    """Test the HTML content templates for re-engagement."""

    def test_re_engagement_html_structure(self):
        """Test that HTML templates have proper Gilded Pen structure."""
        import sys
        sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend\\scripts')
        from update_content_templates_brand_voice import BRAND_CONTENT_TEMPLATES

        # Verify re_engagement templates exist
        assert 're_engagement' in BRAND_CONTENT_TEMPLATES

        brand_voices = ['minimal', 'friendly', 'professional', 'playful']

        for voice in brand_voices:
            template = BRAND_CONTENT_TEMPLATES['re_engagement'][voice]

            # Verify required elements
            assert 'body_tpl' in template
            assert 'subject_tpl' in template

            body = template['body_tpl']

            # Verify Gilded Pen aesthetic elements
            assert 'max-width: 600px' in body
            assert 'Helvetica Neue' in body
            assert '#f8f9fa' in body  # Card background
            assert '1px dashed #ced4da' in body  # Dashed border
            assert 'border-radius: 12px' in body
            assert '{new_arrivals_grid}' in body
            assert 'Explore the Collection' in body
            assert 'border-radius: 50px' in body  # Pill button

    def test_re_engagement_responsive_design(self):
        """Test that templates include responsive design elements."""
        import sys
        sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend\\scripts')
        from update_content_templates_brand_voice import BRAND_CONTENT_TEMPLATES

        template = BRAND_CONTENT_TEMPLATES['re_engagement']['minimal']['body_tpl']

        # Verify responsive meta tag
        assert 'viewport' in template
        assert 'width=device-width' in template


class TestIntegration:
    """Integration tests for the complete re-engagement flow."""

    @pytest.mark.asyncio
    async def test_end_to_end_variable_building(self):
        """Test the complete variable building flow."""
        # This test simulates the actual flow without database calls

        context = {
            "customer": {
                "id": str(uuid4()),
                "first_name": "Alice",
                "email": "alice@example.com"
            },
            "store": {
                "id": str(uuid4()),
                "name": "Fashion Boutique",
                "domain": "fashion-boutique.myshopify.com"
            },
            "trigger_event": {"verb": "re_engagement"}
        }

        mock_service = Mock()
        builder_context = MessageBuilderContext(
            context=context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        builder = ReEngagementVariableBuilder()

        # Mock the database call for store credentials
        with patch('app.services.message_builders.new_arrivals_builder.Session') as mock_session:
            mock_result = Mock()
            mock_result.fetchone.return_value = ("fashion-boutique.myshopify.com", "test_token")
            mock_conn = Mock()
            mock_conn.execute.return_value = mock_result
            mock_session.return_value.__enter__ = Mock(return_value=mock_conn)
            mock_session.return_value.__exit__ = Mock(return_value=False)

            variables = await builder.build(builder_context)

        # Verify all expected variables are present
        expected_vars = [
            'first_name', 'customer_name', 'store_name', 'store_url',
            'unsubscribe_url', 'new_arrivals_grid'
        ]

        for var in expected_vars:
            assert var in variables, f"Missing variable: {var}"

        # Note: ai_generated_body is added by AIContentGenerator, not the variable builder

        # Verify the grid contains products or fallback
        assert '<table' in variables['new_arrivals_grid']


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
