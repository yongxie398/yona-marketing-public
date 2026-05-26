#!/usr/bin/env python3
"""
Unit tests for refund email functionality.

Tests cover:
- Template variable substitution
- Reply-to header setting
- Admin email notification
- Error handling
"""

import sys
import pytest
import asyncio
from unittest.mock import Mock, patch, MagicMock, AsyncMock
from uuid import UUID, uuid4
from datetime import datetime, timezone

sys.path.insert(0, '.')


class TestRefundConfirmationEmail:
    """Test refund confirmation email sending"""
    
    @pytest.fixture
    def mock_refund(self):
        """Create a mock refund request"""
        refund = Mock()
        refund.id = uuid4()
        refund.store_id = uuid4()
        refund.invoice_id = uuid4()
        refund.amount_requested = 99.99
        refund.amount_approved = 99.99
        refund.currency = "USD"
        refund.shopify_credit_id = "gid://shopify/AppCredit/1234567890"
        refund.processed_at = datetime.now(timezone.utc)
        return refund
    
    @pytest.fixture
    def mock_store(self):
        """Create a mock store"""
        store = Mock()
        store.id = uuid4()
        store.name = "Test Store"
        store.email = "merchant@example.com"
        store.shop_email = None
        store.domain = "test.myshopify.com"
        store.tenant_id = 1
        return store
    
    @pytest.mark.asyncio
    async def test_send_refund_confirmation_uses_template(self, mock_refund, mock_store):
        """Test that refund confirmation uses content template"""
        # Arrange
        from app.services.refund_service import RefundService
        
        mock_template = {
            'id': str(uuid4()),
            'subject_tpl': 'Refund Processed - {store_name}',
            'body_tpl': '<html>Refund: {refund_amount} {currency}</html>'
        }
        
        with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template',
                   AsyncMock(return_value=mock_template)) as mock_get_template:
            with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template',
                       side_effect=lambda tpl, vars: tpl.format(**vars)) as mock_fill:
                with patch('app.services.email_service.EmailService.send_email',
                           return_value={'status': 'success'}) as mock_send:
                    with patch('app.services.database_service.DatabaseService.create_message',
                               AsyncMock(return_value=Mock(id=uuid4()))):
                        
                        # Act
                        await RefundService._send_refund_confirmation_email(mock_refund, mock_store)
                        
                        # Assert
                        mock_get_template.assert_called_once_with(
                            campaign_type='refund_confirmation',
                            brand_voice='professional'
                        )
                        mock_send.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_send_refund_confirmation_sets_reply_to(self, mock_refund, mock_store):
        """Test that reply-to header is set to support@yonamark.com"""
        # Arrange
        from app.services.refund_service import RefundService
        
        mock_template = {
            'id': str(uuid4()),
            'subject_tpl': 'Test Subject',
            'body_tpl': 'Test Body'
        }
        
        with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template',
                   AsyncMock(return_value=mock_template)):
            with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template',
                       return_value='filled'):
                with patch('app.services.email_service.EmailService.send_email',
                           return_value={'status': 'success'}) as mock_send:
                    with patch('app.services.database_service.DatabaseService.create_message',
                               AsyncMock(return_value=Mock(id=uuid4()))):
                        
                        # Act
                        await RefundService._send_refund_confirmation_email(mock_refund, mock_store)
                        
                        # Assert
                        call_args = mock_send.call_args
                        assert call_args.kwargs['reply_to'] == 'support@yonamark.com'
    
    @pytest.mark.asyncio
    async def test_send_refund_confirmation_no_store_email(self, mock_refund, mock_store):
        """Test behavior when store has no email"""
        # Arrange
        from app.services.refund_service import RefundService
        mock_store.email = None
        mock_store.shop_email = None
        
        with patch('app.services.refund_service.logger') as mock_logger:
            # Act
            await RefundService._send_refund_confirmation_email(mock_refund, mock_store)
            
            # Assert
            mock_logger.warning.assert_called_once()


class TestRefundRejectionEmail:
    """Test refund rejection email sending"""
    
    @pytest.fixture
    def mock_refund(self):
        """Create a mock refund request"""
        refund = Mock()
        refund.id = uuid4()
        refund.store_id = uuid4()
        refund.invoice_id = uuid4()
        refund.amount_requested = 99.99
        refund.currency = "USD"
        refund.reviewed_at = datetime.now(timezone.utc)
        return refund
    
    @pytest.fixture
    def mock_store(self):
        """Create a mock store"""
        store = Mock()
        store.id = uuid4()
        store.name = "Test Store"
        store.email = "merchant@example.com"
        store.shop_email = None
        store.domain = "test.myshopify.com"
        store.tenant_id = 1
        return store
    
    @pytest.mark.asyncio
    async def test_send_refund_rejection_uses_template(self, mock_refund, mock_store):
        """Test that refund rejection uses content template"""
        # Arrange
        from app.services.refund_service import RefundService
        
        mock_template = {
            'id': str(uuid4()),
            'subject_tpl': 'Refund Update - {store_name}',
            'body_tpl': '<html>Rejected: {rejection_reason}</html>'
        }
        
        with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template',
                   AsyncMock(return_value=mock_template)) as mock_get_template:
            with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template',
                       side_effect=lambda tpl, vars: tpl.format(**vars)) as mock_fill:
                with patch('app.services.email_service.EmailService.send_email',
                           return_value={'status': 'success'}) as mock_send:
                    with patch('app.services.database_service.DatabaseService.create_message',
                               AsyncMock(return_value=Mock(id=uuid4()))):
                        
                        # Act
                        await RefundService._send_refund_rejection_email(
                            mock_refund, mock_store, "Outside refund window"
                        )
                        
                        # Assert
                        mock_get_template.assert_called_once_with(
                            campaign_type='refund_rejection',
                            brand_voice='professional'
                        )
    
    @pytest.mark.asyncio
    async def test_send_refund_rejection_sets_reply_to(self, mock_refund, mock_store):
        """Test that reply-to header is set for rejection emails"""
        # Arrange
        from app.services.refund_service import RefundService
        
        mock_template = {
            'id': str(uuid4()),
            'subject_tpl': 'Test Subject',
            'body_tpl': 'Test Body'
        }
        
        with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template',
                   AsyncMock(return_value=mock_template)):
            with patch('app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template',
                       return_value='filled'):
                with patch('app.services.email_service.EmailService.send_email',
                           return_value={'status': 'success'}) as mock_send:
                    with patch('app.services.database_service.DatabaseService.create_message',
                               AsyncMock(return_value=Mock(id=uuid4()))):
                        
                        # Act
                        await RefundService._send_refund_rejection_email(
                            mock_refund, mock_store, "Test reason"
                        )
                        
                        # Assert
                        call_args = mock_send.call_args
                        assert call_args.kwargs['reply_to'] == 'support@yonamark.com'


class TestAdminNotification:
    """Test admin notification for credit failures"""
    
    @pytest.fixture
    def mock_refund(self):
        """Create a mock refund request"""
        refund = Mock()
        refund.id = uuid4()
        refund.store_id = uuid4()
        refund.invoice_id = uuid4()
        refund.amount_requested = 99.99
        refund.currency = "USD"
        return refund
    
    @pytest.mark.asyncio
    async def test_notify_admin_sends_email(self, mock_refund):
        """Test that admin notification sends email to admin@yonamark.com"""
        # Arrange
        from app.services.refund_service import RefundService
        
        with patch('app.services.email_service.EmailService.send_email',
                   return_value={'status': 'success'}) as mock_send:
            with patch('app.services.refund_service.logger') as mock_logger:
                
                # Act
                await RefundService._notify_admin_credit_failure(
                    mock_refund, "GraphQL error: credit creation failed"
                )
                
                # Assert
                mock_send.assert_called_once()
                call_args = mock_send.call_args
                assert call_args.kwargs['to_emails'] == 'admin@yonamark.com'
                assert '[ACTION REQUIRED]' in call_args.kwargs['subject']
                mock_logger.info.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_notify_admin_includes_refund_details(self, mock_refund):
        """Test that admin email includes all refund details"""
        # Arrange
        from app.services.refund_service import RefundService
        
        with patch('app.services.email_service.EmailService.send_email',
                   return_value={'status': 'success'}) as mock_send:
            
            # Act
            await RefundService._notify_admin_credit_failure(
                mock_refund, "Test error message"
            )
            
            # Assert
            call_args = mock_send.call_args
            html_content = call_args.kwargs['content']
            assert str(mock_refund.id) in html_content
            assert str(mock_refund.store_id) in html_content
            assert str(mock_refund.invoice_id) in html_content
            assert '99.99' in html_content
            assert 'Test error message' in html_content
    
    @pytest.mark.asyncio
    async def test_notify_admin_sets_reply_to(self, mock_refund):
        """Test that admin email has reply-to set"""
        # Arrange
        from app.services.refund_service import RefundService
        
        with patch('app.services.email_service.EmailService.send_email',
                   return_value={'status': 'success'}) as mock_send:
            
            # Act
            await RefundService._notify_admin_credit_failure(
                mock_refund, "Test error"
            )
            
            # Assert
            call_args = mock_send.call_args
            assert call_args.kwargs['reply_to'] == 'support@yonamark.com'


class TestTemplateVariables:
    """Test template variable substitution"""
    
    def test_refund_confirmation_variables(self):
        """Test all required variables for confirmation template"""
        from app.services.enhanced_ai_agent import enhanced_ai_agent_service
        
        template = '{store_name} {refund_amount} {currency} {credit_id} {refund_id} {processed_at}'
        variables = {
            'store_name': 'Test Store',
            'refund_amount': '99.99',
            'currency': 'USD',
            'credit_id': 'credit123',
            'refund_id': 'refund456',
            'processed_at': '2024-01-01 12:00 UTC'
        }
        
        result = enhanced_ai_agent_service._fill_template(template, variables)
        
        assert 'Test Store' in result
        assert '99.99' in result
        assert 'USD' in result
        assert 'credit123' in result
        assert 'refund456' in result
        assert '2024-01-01' in result
    
    def test_refund_rejection_variables(self):
        """Test all required variables for rejection template"""
        from app.services.enhanced_ai_agent import enhanced_ai_agent_service
        
        template = '{store_name} {refund_amount} {currency} {invoice_id} {rejection_reason} {refund_id} {reviewed_at}'
        variables = {
            'store_name': 'Test Store',
            'refund_amount': '99.99',
            'currency': 'USD',
            'invoice_id': 'inv123',
            'rejection_reason': 'Outside window',
            'refund_id': 'refund456',
            'reviewed_at': '2024-01-01 12:00 UTC'
        }
        
        result = enhanced_ai_agent_service._fill_template(template, variables)
        
        assert 'Test Store' in result
        assert '99.99' in result
        assert 'USD' in result
        assert 'inv123' in result
        assert 'Outside window' in result
        assert 'refund456' in result
        assert '2024-01-01' in result


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
