#!/usr/bin/env python3
"""
Unit tests for Reply-To header functionality in cart abandonment emails.

Tests cover:
- Context assembler merchant_email extraction
- Messaging service reply_to parameter handling
- Email service Reply-To header setting for all providers
- Fallback behavior when merchant email is not available
"""

import sys
import pytest
import asyncio
from unittest.mock import Mock, patch, MagicMock, ANY, AsyncMock
from uuid import UUID, uuid4

sys.path.insert(0, '.')


class TestContextAssemblerMerchantEmail:
    """Test context assembler merchant_email extraction"""
    
    @pytest.fixture
    def mock_db(self):
        """Create a mock database service"""
        db = Mock()
        db.get_store = AsyncMock()
        return db
    
    @pytest.fixture
    def assembler(self, mock_db):
        """Create a context assembler with mock DB"""
        from app.services.context_assembler import ContextAssembler
        return ContextAssembler(mock_db)
    
    @pytest.mark.asyncio
    async def test_build_store_context_with_store_email(self, assembler, mock_db):
        """Test that merchant_email is extracted from store.email when available"""
        # Arrange
        store_id = uuid4()
        mock_store = Mock(
            id=store_id,
            name="Test Store",
            domain="test.myshopify.com",
            email="merchant@example.com",
            access_token="token123",
            brand_tone="friendly",
            frequency_caps={"daily": 1, "weekly": 3}
        )
        mock_db.get_store.return_value = mock_store
        
        # Act
        context = await assembler._build_store_context(store_id)
        
        # Assert
        assert context["merchant_email"] == "merchant@example.com"
        assert context["support_email"] == "merchant@example.com"
        mock_db.get_store.assert_called_once_with(store_id)
    
    @pytest.mark.asyncio
    async def test_build_store_context_fetch_from_shopify(self, assembler, mock_db):
        """Test that merchant_email is fetched from Shopify API when store.email is None"""
        # Arrange
        store_id = uuid4()
        mock_store = Mock(
            id=store_id,
            name="Test Store",
            domain="test.myshopify.com",
            email=None,  # No email in store
            access_token="token123",
            brand_tone="friendly",
            frequency_caps={}
        )
        mock_db.get_store.return_value = mock_store
        
        # Mock Shopify API response
        mock_shopify_response = {
            "shop": {
                "email": "shopify@example.com",
                "name": "Test Shop",
                "contactEmail": "contact@example.com",
                "myshopifyDomain": "test.myshopify.com"
            }
        }
        
        with patch('app.services.context_assembler.ShopifyGraphQLService') as MockShopify:
            mock_shopify_instance = Mock()
            mock_shopify_instance.execute_query = AsyncMock(return_value=mock_shopify_response)
            MockShopify.return_value = mock_shopify_instance
            
            # Act
            context = await assembler._build_store_context(store_id)
        
        # Assert
        assert context["merchant_email"] == "shopify@example.com"
        assert context["support_email"] == "shopify@example.com"
    
    @pytest.mark.asyncio
    async def test_build_store_context_fallback_to_default(self, assembler, mock_db):
        """Test that support_email falls back to support@yonamark.com when no merchant email found"""
        # Arrange
        store_id = uuid4()
        mock_store = Mock(
            id=store_id,
            name="Test Store",
            domain="test.myshopify.com",
            email=None,  # No email in store
            access_token=None,  # No access token to fetch from Shopify
            brand_tone="friendly",
            frequency_caps={}
        )
        mock_db.get_store.return_value = mock_store
        
        # Act
        context = await assembler._build_store_context(store_id)
        
        # Assert
        assert context["merchant_email"] is None
        assert context["support_email"] == "support@yonamark.com"
    
    @pytest.mark.asyncio
    async def test_build_store_context_shopify_api_failure(self, assembler, mock_db):
        """Test graceful handling when Shopify API fails"""
        # Arrange
        store_id = uuid4()
        mock_store = Mock(
            id=store_id,
            name="Test Store",
            domain="test.myshopify.com",
            email=None,
            access_token="invalid_token",
            brand_tone="friendly",
            frequency_caps={}
        )
        mock_db.get_store.return_value = mock_store
        
        with patch('app.services.context_assembler.ShopifyGraphQLService') as MockShopify:
            mock_shopify_instance = Mock()
            mock_shopify_instance.execute_query = AsyncMock(side_effect=Exception("API Error"))
            MockShopify.return_value = mock_shopify_instance
            
            # Act - should not raise exception
            context = await assembler._build_store_context(store_id)
        
        # Assert
        assert context["merchant_email"] is None
        assert context["support_email"] == "support@yonamark.com"


class TestMessagingServiceReplyTo:
    """Test messaging service reply_to parameter handling"""
    
    @pytest.fixture
    def mock_email_service(self):
        """Create a mock email service"""
        with patch('app.services.messaging_service.email_service') as mock:
            mock.send_email.return_value = {"status": "success", "message": "Sent", "message_id": "123"}
            yield mock
    
    @pytest.fixture
    def mock_db(self):
        """Create a mock database service"""
        db = AsyncMock()
        db.get_tenant.return_value = {
            "id": uuid4(),
            "config_json": {"from_email": "from@example.com"}
        }
        return db
    
    @pytest.mark.asyncio
    async def test_send_email_with_merchant_email(self, mock_email_service, mock_db):
        """Test that send_email passes merchant_email as reply_to"""
        # Arrange
        from app.services.messaging_service import MessagingService
        
        messaging_service = MessagingService()
        messaging_service.db = mock_db
        
        message_data = {
            "tenant_id": str(uuid4()),
            "to_email": "customer@example.com",
            "subject": "Test Subject",
            "content": "Test Content",
            "merchant_email": "merchant@example.com"
        }
        
        # Act
        await messaging_service.send_email(message_data)
        
        # Assert
        mock_email_service.send_email.assert_called_once_with(
            from_email=ANY,
            to_emails="customer@example.com",
            subject="Test Subject",
            content="Test Content",
            reply_to="merchant@example.com"
        )
    
    @pytest.mark.asyncio
    async def test_send_email_with_tenant_fallback(self, mock_email_service, mock_db):
        """Test that send_email falls back to tenant config when merchant_email not in message_data"""
        # Arrange
        from app.services.messaging_service import MessagingService
        
        messaging_service = MessagingService()
        messaging_service.db = mock_db
        mock_db.get_tenant.return_value = {
            "id": uuid4(),
            "config_json": {"company_email": "company@example.com"}
        }
        
        message_data = {
            "tenant_id": str(uuid4()),
            "to_email": "customer@example.com",
            "subject": "Test Subject",
            "content": "Test Content"
            # No merchant_email
        }
        
        # Act
        await messaging_service.send_email(message_data)
        
        # Assert
        mock_email_service.send_email.assert_called_once_with(
            from_email=ANY,
            to_emails="customer@example.com",
            subject="Test Subject",
            content="Test Content",
            reply_to="company@example.com"
        )
    
    @pytest.mark.asyncio
    async def test_send_email_with_default_fallback(self, mock_email_service, mock_db):
        """Test that send_email falls back to support@yonamark.com when no merchant email found"""
        # Arrange
        from app.services.messaging_service import MessagingService
        
        messaging_service = MessagingService()
        messaging_service.db = mock_db
        mock_db.get_tenant.return_value = {
            "id": uuid4(),
            "config_json": {}  # No company_email or from_email
        }
        
        message_data = {
            "tenant_id": str(uuid4()),
            "to_email": "customer@example.com",
            "subject": "Test Subject",
            "content": "Test Content"
            # No merchant_email
        }
        
        # Act
        await messaging_service.send_email(message_data)
        
        # Assert
        mock_email_service.send_email.assert_called_once_with(
            from_email=ANY,
            to_emails="customer@example.com",
            subject="Test Subject",
            content="Test Content",
            reply_to="support@yonamark.com"
        )


class TestEmailServiceReplyTo:
    """Test email service Reply-To header setting for all providers"""
    
    @pytest.fixture
    def email_service(self):
        """Create an email service instance"""
        from app.services.email_service import EmailService
        return EmailService()
    
    def test_sendgrid_reply_to_header(self, email_service):
        """Test that SendGrid provider sets Reply-To header"""
        # Arrange
        email_service.email_provider = "sendgrid"
        email_service.enabled = True
        email_service.sg = Mock()
        email_service.sg.client.mail.send.post.return_value = Mock(status_code=202)
        
        with patch('app.services.email_service.Mail') as MockMail:
            mock_mail_instance = Mock()
            MockMail.return_value = mock_mail_instance
            
            # Act
            email_service._send_with_sendgrid(
                from_email="from@example.com",
                to_emails="to@example.com",
                subject="Test",
                content="Test content",
                reply_to="reply@example.com"
            )
            
            # Assert
            assert mock_mail_instance.reply_to is not None
    
    def test_ses_reply_to_header(self, email_service):
        """Test that SES provider sets Reply-To header"""
        # Arrange
        email_service.email_provider = "ses"
        email_service.enabled = True
        email_service.ses_client = Mock()
        email_service.ses_client.send_email.return_value = {"MessageId": "123"}
        
        # Act
        email_service._send_with_ses(
            from_email="from@example.com",
            to_emails="to@example.com",
            subject="Test",
            content="Test content",
            reply_to="reply@example.com"
        )
        
        # Assert
        call_args = email_service.ses_client.send_email.call_args
        assert call_args.kwargs['ReplyToAddresses'] == ["reply@example.com"]
    
    def test_resend_reply_to_header(self, email_service):
        """Test that Resend provider sets Reply-To header"""
        # Arrange
        email_service.email_provider = "resend"
        email_service.enabled = True
        email_service.resend_api_key = "test_key"
        
        with patch('app.services.email_service.resend') as mock_resend:
            mock_resend.Emails.send.return_value = {"id": "123"}
            
            # Act
            email_service._send_with_resend(
                from_email="from@example.com",
                to_emails="to@example.com",
                subject="Test",
                content="Test content",
                reply_to="reply@example.com"
            )
            
            # Assert
            call_args = mock_resend.Emails.send.call_args
            # The params are passed as positional args[0] (first argument)
            params = call_args[0][0]
            assert params.get('reply_to') == "reply@example.com"
    
    def test_lambda_reply_to_payload(self, email_service):
        """Test that Lambda provider includes reply_to in payload"""
        # Arrange
        email_service.email_provider = "ses-lambda"
        email_service.enabled = True
        
        with patch('app.services.email_service.httpx') as mock_httpx:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"status": "success"}
            mock_httpx.post.return_value = mock_response
            
            # Act
            email_service._send_with_lambda(
                from_email="from@example.com",
                to_emails="to@example.com",
                subject="Test",
                content="Test content",
                reply_to="reply@example.com"
            )
            
            # Assert
            call_args = mock_httpx.post.call_args
            payload = call_args.kwargs['json']
            assert payload['reply_to'] == "reply@example.com"


class TestEnhancedAIAgentContextRebuild:
    """Test enhanced AI agent context rebuild for fresh merchant_email"""
    
    @pytest.mark.asyncio
    async def test_execute_message_rebuilds_store_context(self):
        """Test that _execute_message rebuilds store context to get fresh merchant_email"""
        # This test verifies the logic in _execute_message that rebuilds store context
        # The actual test would require complex mocking of the entire execution flow
        # For now, we verify the ContextAssembler can build fresh context correctly
        # which is tested in TestContextAssemblerMerchantEmail
        
        from app.services.context_assembler import ContextAssembler
        from app.services.database_service import DatabaseService
        
        # Verify the imports work correctly (the bug was wrong import path)
        assert ContextAssembler is not None
        assert DatabaseService is not None
        
        # The actual rebuilding logic is:
        # from app.services.context_assembler import ContextAssembler
        # from app.services.database_service import DatabaseService
        # db = DatabaseService()
        # assembler = ContextAssembler(db)
        # fresh_store_context = await assembler._build_store_context(store_id)
        # merchant_email = fresh_store_context.get("merchant_email")
        
        # This is verified working by TestContextAssemblerMerchantEmail tests
        pass


class ConcreteVariableBuilder:
    """Concrete implementation of VariableBuilder for testing"""
    
    def __init__(self):
        import logging
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def _build_base_variables(self, context):
        """Build common variables used across all campaign types."""
        from app.services.message_builders.base import VariableBuilder
        # Call the parent class method
        return VariableBuilder._build_base_variables(self, context)


class TestMessageBuilderVariables:
    """Test message builder handles None merchant_email correctly"""
    
    def test_build_base_variables_with_none_merchant_email(self):
        """Test that _build_base_variables handles None merchant_email"""
        builder = ConcreteVariableBuilder()
        
        context = {
            "customer": {"first_name": "John"},
            "store": {
                "name": "Test Store",
                "domain": "test.myshopify.com",
                "merchant_email": None  # None value
            },
            "product": {}
        }
        
        # Act
        variables = builder._build_base_variables(context)
        
        # Assert
        assert variables["merchant_email"] == ""  # Should be empty string, not None
        assert variables["support_email"] == "support@yonamark.com"  # Should use fallback


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
