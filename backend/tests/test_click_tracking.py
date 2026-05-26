"""
Tests for Click Tracking System

Tests:
1. Token generation and validation
2. Redirect endpoint behavior
3. Link transformation
4. Attribution flow
"""

import pytest
from datetime import datetime, timedelta
from uuid import uuid4
from app.services.tracking_token_service import TrackingTokenService, tracking_token_service
from app.services.link_transformer import LinkTransformer, link_transformer


class TestTrackingTokenService:
    """Tests for tracking token service"""
    
    def test_generate_token(self):
        """Test token generation"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        campaign_type = "cart_abandonment"
        original_url = "https://store.com/products/shoes"
        
        token = tracking_token_service.generate_token(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            original_url=original_url
        )
        
        assert token is not None
        assert isinstance(token, str)
        assert "." in token  # Token format: payload.signature
    
    def test_validate_valid_token(self):
        """Test validation of a valid token"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        campaign_type = "cart_abandonment"
        original_url = "https://store.com/products/shoes"
        
        token = tracking_token_service.generate_token(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            original_url=original_url
        )
        
        payload = tracking_token_service.validate_token(token)
        
        assert payload is not None
        assert payload.store_id == str(store_id)
        assert payload.customer_id == str(customer_id)
        assert payload.message_id == str(message_id)
        assert payload.campaign_type == campaign_type
        assert payload.original_url == original_url
    
    def test_validate_invalid_token(self):
        """Test validation of an invalid token"""
        invalid_token = "invalid.token.here"
        
        payload = tracking_token_service.validate_token(invalid_token)
        
        assert payload is None
    
    def test_validate_tampered_token(self):
        """Test validation of a tampered token"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        
        token = tracking_token_service.generate_token(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type="cart_abandonment",
            original_url="https://store.com/products/shoes"
        )
        
        parts = token.split(".")
        tampered_token = parts[0][:-5] + "xxxxx" + "." + parts[1]
        
        payload = tracking_token_service.validate_token(tampered_token)
        
        assert payload is None
    
    def test_generate_tracking_url(self):
        """Test tracking URL generation"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        campaign_type = "cart_abandonment"
        original_url = "https://store.com/products/shoes"
        
        tracking_url = tracking_token_service.generate_tracking_url(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            original_url=original_url
        )
        
        assert tracking_url is not None
        assert "/r/" in tracking_url
    
    def test_generate_utm_url(self):
        """Test UTM URL generation"""
        original_url = "https://store.com/products/shoes"
        campaign_type = "cart_abandonment"
        message_id = str(uuid4())
        
        utm_url = tracking_token_service.generate_utm_url(
            original_url=original_url,
            campaign_type=campaign_type,
            message_id=message_id
        )
        
        assert "utm_source=ai_revenue_agent" in utm_url
        assert "utm_medium=email" in utm_url
        assert f"utm_campaign={campaign_type}" in utm_url
        assert f"utm_content={message_id}" in utm_url
    
    def test_generate_utm_url_with_existing_params(self):
        """Test UTM URL generation when URL already has parameters"""
        original_url = "https://store.com/products/shoes?variant=123"
        campaign_type = "cart_abandonment"
        message_id = str(uuid4())
        
        utm_url = tracking_token_service.generate_utm_url(
            original_url=original_url,
            campaign_type=campaign_type,
            message_id=message_id
        )
        
        assert "variant=123" in utm_url
        assert "&utm_source=ai_revenue_agent" in utm_url


class TestLinkTransformer:
    """Tests for link transformer service"""
    
    def test_find_all_links(self):
        """Test finding all links in HTML content"""
        content = """
        <html>
            <body>
                <a href="https://store.com/products/shoes">Shoes</a>
                <a href="https://store.com/cart">Cart</a>
                <a href="mailto:test@example.com">Email</a>
            </body>
        </html>
        """
        
        links = link_transformer._find_all_links(content)
        
        assert len(links) == 3
    
    def test_is_product_link(self):
        """Test product link detection"""
        assert link_transformer._is_product_link("https://store.com/products/shoes")
        assert link_transformer._is_product_link("https://store.com/cart")
        assert link_transformer._is_product_link("https://store.com/checkout")
        assert not link_transformer._is_product_link("https://store.com/pages/about")
    
    def test_is_trackable_url(self):
        """Test trackable URL detection"""
        assert link_transformer._is_trackable_url("https://store.com/products/shoes")
        assert not link_transformer._is_trackable_url("mailto:test@example.com")
        assert not link_transformer._is_trackable_url("#section")
        assert not link_transformer._is_trackable_url("https://store.com/unsubscribe")
    
    def test_transform_links(self):
        """Test link transformation in HTML content"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        campaign_type = "cart_abandonment"
        
        content = """
        <html>
            <body>
                <a href="https://store.com/products/shoes">Shoes</a>
                <a href="https://store.com/cart">Cart</a>
                <a href="mailto:test@example.com">Email</a>
            </body>
        </html>
        """
        
        transformed = link_transformer.transform_links(
            content=content,
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type
        )
        
        assert "/r/" in transformed
        assert "mailto:test@example.com" in transformed
    
    def test_skip_unsubscribe_links(self):
        """Test that unsubscribe links are not transformed"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        campaign_type = "cart_abandonment"
        
        content = """
        <html>
            <body>
                <a href="https://store.com/products/shoes">Shoes</a>
                <a href="https://store.com/unsubscribe">Unsubscribe</a>
            </body>
        </html>
        """
        
        transformed = link_transformer.transform_links(
            content=content,
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type
        )
        
        assert "/r/" in transformed
        assert "unsubscribe" in transformed.lower()
        assert transformed.count("/r/") == 1  # Only product link transformed


class TestClickTrackingIntegration:
    """Integration tests for click tracking flow"""
    
    def test_full_tracking_flow(self):
        """Test complete tracking flow from token generation to validation"""
        store_id = uuid4()
        customer_id = uuid4()
        message_id = uuid4()
        campaign_type = "cart_abandonment"
        original_url = "https://store.com/products/shoes?variant=123"
        
        token = tracking_token_service.generate_token(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            original_url=original_url
        )
        
        payload = tracking_token_service.validate_token(token)
        
        assert payload is not None
        assert payload.original_url == original_url
        
        utm_url = tracking_token_service.generate_utm_url(
            original_url=payload.original_url,
            campaign_type=payload.campaign_type,
            message_id=payload.message_id
        )
        
        assert original_url.split("?")[0] in utm_url
        assert "utm_source=ai_revenue_agent" in utm_url
        assert "variant=123" in utm_url


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
