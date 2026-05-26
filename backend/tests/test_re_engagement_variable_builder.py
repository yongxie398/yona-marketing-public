"""
Tests for Re-engagement Variable Builder

This module tests the ReEngagementVariableBuilder class.
"""

import pytest
import asyncio
from datetime import datetime, timezone
from unittest.mock import Mock, patch, AsyncMock
from uuid import uuid4

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.services.message_builders.variable_builders import ReEngagementVariableBuilder, MessageBuilderContext


class TestReEngagementVariableBuilder:
    """Test the ReEngagementVariableBuilder class."""

    @pytest.fixture
    def builder(self):
        return ReEngagementVariableBuilder()

    @pytest.fixture
    def mock_context(self):
        return {
            "customer": {
                "id": str(uuid4()),
                "first_name": "John",
                "last_name": "Doe",
                "email": "john@example.com",
                "email_opt_in": True,
                "days_since_last_order": 35
            },
            "store": {
                "id": str(uuid4()),
                "name": "Test Store",
                "domain": "test-store.myshopify.com",
                "access_token": "test_token"
            },
            "trigger_event": {
                "verb": "re_engagement",
                "payload": {}
            }
        }

    @pytest.fixture
    def mock_service(self):
        return Mock()

    @pytest.mark.asyncio
    async def test_build_includes_first_name(self, builder, mock_context, mock_service):
        """Test that first_name is included in variables."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        assert "first_name" in variables
        assert variables["first_name"] == "John"

    @pytest.mark.asyncio
    async def test_build_includes_customer_name(self, builder, mock_context, mock_service):
        """Test that customer_name is included in variables."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        assert "customer_name" in variables
        assert variables["customer_name"] == "John"

    @pytest.mark.asyncio
    async def test_build_includes_store_name(self, builder, mock_context, mock_service):
        """Test that store_name is included in variables."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        assert "store_name" in variables
        assert variables["store_name"] == "Test Store"

    @pytest.mark.asyncio
    async def test_build_includes_store_url(self, builder, mock_context, mock_service):
        """Test that store_url is included in variables."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        assert "store_url" in variables
        assert variables["store_url"] == "https://test-store.myshopify.com"

    @pytest.mark.asyncio
    async def test_build_includes_unsubscribe_url(self, builder, mock_context, mock_service):
        """Test that unsubscribe_url is included in variables."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        assert "unsubscribe_url" in variables
        assert variables["unsubscribe_url"] == "https://test-store.myshopify.com/unsubscribe"

    @pytest.mark.asyncio
    async def test_build_includes_new_arrivals_grid(self, builder, mock_context, mock_service):
        """Test that new_arrivals_grid is included in variables."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        assert "new_arrivals_grid" in variables
        assert variables["new_arrivals_grid"] == "<table>Mock Grid</table>"

    @pytest.mark.asyncio
    async def test_build_clears_cart_variables(self, builder, mock_context, mock_service):
        """Test that cart-related variables are cleared for re-engagement."""
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        # Cart variables should be cleared/empty
        assert variables.get("cart_count") == "0"
        assert variables.get("subtotal") == ""
        assert variables.get("product_images") == "[]"

    @pytest.mark.asyncio
    async def test_build_without_store_domain(self, builder, mock_context, mock_service):
        """Test building variables when store domain is missing."""
        mock_context["store"]["domain"] = ""
        
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        # Should use fallback values
        assert variables["store_url"] == "#"
        assert variables["unsubscribe_url"] == "#"

    @pytest.mark.asyncio
    async def test_build_without_customer_first_name(self, builder, mock_context, mock_service):
        """Test building variables when customer first_name is missing."""
        mock_context["customer"]["first_name"] = None
        
        builder_context = MessageBuilderContext(
            context=mock_context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Mock Grid</table>"
            variables = await builder.build(builder_context)

        # Should use fallback - implementation may return empty string or "there"
        assert variables["first_name"] in ["", "there"]  # Accept either implementation
        assert variables["customer_name"] in ["", "there"]


class TestReEngagementVariableBuilderIntegration:
    """Integration tests for ReEngagementVariableBuilder."""

    @pytest.fixture
    def builder(self):
        return ReEngagementVariableBuilder()

    @pytest.mark.asyncio
    async def test_full_context_build(self, builder):
        """Test building variables with full context."""
        context = {
            "customer": {
                "id": str(uuid4()),
                "first_name": "Alice",
                "last_name": "Smith",
                "email": "alice@example.com",
                "email_opt_in": True,
                "days_since_last_order": 42
            },
            "store": {
                "id": str(uuid4()),
                "name": "Fashion Boutique",
                "domain": "fashion-boutique.myshopify.com",
                "access_token": "token123"
            },
            "trigger_event": {
                "verb": "re_engagement",
                "payload": {
                    "trigger_reason": "customer_inactivity"
                }
            }
        }

        mock_service = Mock()
        builder_context = MessageBuilderContext(
            context=context,
            service=mock_service,
            campaign_type="re_engagement"
        )

        with patch('app.services.message_builders.new_arrivals_builder.NewArrivalsBuilder.build_new_arrivals_grid', new_callable=AsyncMock) as mock_grid:
            mock_grid.return_value = "<table>Product Grid HTML</table>"
            
            variables = await builder.build(builder_context)

        # Verify all expected variables
        expected_vars = [
            "first_name", "customer_name", "store_name", "store_url",
            "unsubscribe_url", "new_arrivals_grid", "cart_count",
            "subtotal", "product_images"
        ]
        
        for var in expected_vars:
            assert var in variables, f"Missing variable: {var}"

        # Verify values
        assert variables["first_name"] == "Alice"
        assert variables["store_name"] == "Fashion Boutique"
        assert variables["store_url"] == "https://fashion-boutique.myshopify.com"
        assert variables["new_arrivals_grid"] == "<table>Product Grid HTML</table>"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
