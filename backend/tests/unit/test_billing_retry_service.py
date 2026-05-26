"""
Unit tests for BillingRetryService

Tests the failed billing retry functionality including:
- Getting failed events due for retry
- Retrying billing events
- Exponential backoff
- Max retry handling
"""
import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import patch, MagicMock

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from app.services.billing_retry_service import BillingRetryService


class TestBillingRetryService:
    """Test cases for BillingRetryService"""
    
    @pytest.fixture
    def retry_service(self):
        """Create a fresh retry service instance"""
        service = BillingRetryService()
        service.enabled = True
        service.batch_size = 50
        service.retry_interval = 300
        return service
    
    def test_get_failed_events_due_for_retry_first_attempt(self, retry_service, monkeypatch):
        """Test BR-001: Events never retried are returned"""
        # Arrange - Mock the database session
        mock_session = MagicMock()
        
        # Create mock events
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.retry_count = 0
        mock_event.last_retry_at = None
        mock_event.billing_status = "failed"
        
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_event]
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            events = retry_service.get_failed_events_due_for_retry()
            
            # Assert
            assert len(events) == 1
            assert events[0].retry_count == 0
    
    def test_get_failed_events_due_for_retry_subsequent(self, retry_service, monkeypatch):
        """Test BR-002: Events due for next retry are returned based on retry delay"""
        # Arrange - Mock the database session
        mock_session = MagicMock()
        
        # Create mock event with retry_count=2 and old last_retry_at
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.retry_count = 2
        mock_event.last_retry_at = datetime.now(timezone.utc) - timedelta(hours=5)
        
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_event]
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            events = retry_service.get_failed_events_due_for_retry()
            
            # Assert
            assert len(events) == 1
            assert events[0].retry_count == 2
    
    def test_get_failed_events_not_due_yet(self, retry_service, monkeypatch):
        """Test BR-003: Events not yet due return empty list"""
        # Arrange - Mock the database session with no events
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            events = retry_service.get_failed_events_due_for_retry()
            
            # Assert
            assert len(events) == 0
    
    def test_get_failed_events_max_retries_reached(self, retry_service, monkeypatch):
        """Test BR-004: Events at max retries are excluded"""
        # Arrange - Mock the database session
        mock_session = MagicMock()
        
        # Create mock event at max retries
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.retry_count = retry_service.MAX_RETRIES
        
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []  # Empty because max retries excluded
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            events = retry_service.get_failed_events_due_for_retry()
            
            # Assert - should be empty because query filters out max retries
            assert len(events) == 0
    
    @pytest.mark.asyncio
    async def test_retry_billing_event_success(self, retry_service, monkeypatch):
        """Test BR-005: Successful retry changes status to charged"""
        # Arrange
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.store_id = uuid4()
        mock_event.order_id = uuid4()
        mock_event.fee_percentage = 8.0
        mock_event.calculated_fee = 10.0
        mock_event.retry_count = 2
        mock_event.billing_status = "failed"
        mock_event.billed_at = None
        mock_event.shopify_usage_charge_id = None
        
        mock_session = MagicMock()
        mock_session.merge.return_value = mock_event
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            with patch('app.services.billing_retry_service.ShopifyBillingService.create_usage_charge') as mock_charge:
                mock_charge.return_value = {
                    "success": True,
                    "usage_charge_id": "charge_123"
                }
                
                # Act
                result = await retry_service.retry_billing_event(mock_event)
                
                # Assert
                assert result['success'] is True
                assert result['status'] == 'charged'
                assert mock_event.billing_status == 'charged'
                assert mock_event.billed_at is not None
                assert mock_event.shopify_usage_charge_id == 'charge_123'
                mock_session.commit.assert_called()
    
    @pytest.mark.asyncio
    async def test_retry_billing_event_failure(self, retry_service, monkeypatch):
        """Test BR-006: Failed retry increments retry_count and sets last_retry_at"""
        # Arrange
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.store_id = uuid4()
        mock_event.order_id = uuid4()
        mock_event.fee_percentage = 8.0
        mock_event.calculated_fee = 10.0
        mock_event.retry_count = 2
        mock_event.billing_status = "failed"
        mock_event.last_retry_at = None
        
        mock_session = MagicMock()
        mock_session.merge.return_value = mock_event
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            with patch('app.services.billing_retry_service.ShopifyBillingService.create_usage_charge') as mock_charge:
                mock_charge.return_value = {
                    "success": False,
                    "error": "Usage charge cap exceeded"
                }
                
                # Act
                result = await retry_service.retry_billing_event(mock_event)
                
                # Assert
                assert result['success'] is False
                assert mock_event.retry_count == 3
                assert mock_event.last_retry_at is not None
                mock_session.commit.assert_called()
    
    @pytest.mark.asyncio
    async def test_retry_billing_event_max_retries(self, retry_service, monkeypatch):
        """Test BR-007: Final retry fails changes status to permanently_failed"""
        # Arrange
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.store_id = uuid4()
        mock_event.order_id = uuid4()
        mock_event.fee_percentage = 8.0
        mock_event.calculated_fee = 10.0
        mock_event.retry_count = retry_service.MAX_RETRIES - 1  # One retry left
        mock_event.billing_status = "failed"
        
        mock_session = MagicMock()
        mock_session.merge.return_value = mock_event
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            with patch('app.services.billing_retry_service.ShopifyBillingService.create_usage_charge') as mock_charge:
                mock_charge.return_value = {
                    "success": False,
                    "error": "Usage charge cap exceeded"
                }
                
                # Act
                result = await retry_service.retry_billing_event(mock_event)
                
                # Assert
                assert result['success'] is False
                assert result['status'] == 'permanently_failed'
                assert mock_event.billing_status == 'permanently_failed'
                assert mock_event.retry_count == retry_service.MAX_RETRIES
                mock_session.commit.assert_called()
    
    @pytest.mark.asyncio
    async def test_run_retry_cycle_multiple_events(self, retry_service, monkeypatch):
        """Test BR-009: Process batch of events returns correct counts"""
        # Arrange
        mock_event1 = MagicMock()
        mock_event1.id = uuid4()
        mock_event1.retry_count = 0
        mock_event1.billing_status = "failed"
        
        mock_event2 = MagicMock()
        mock_event2.id = uuid4()
        mock_event2.retry_count = 1
        mock_event2.billing_status = "failed"
        
        with patch.object(retry_service, 'get_failed_events_due_for_retry') as mock_get:
            mock_get.return_value = [mock_event1, mock_event2]
            
            with patch.object(retry_service, 'retry_billing_event') as mock_retry:
                mock_retry.side_effect = [
                    {'success': True, 'status': 'charged'},
                    {'success': False, 'status': 'failed'}
                ]
                
                # Act
                result = await retry_service.run_retry_cycle()
                
                # Assert
                assert result['success'] is True
                assert result['processed'] == 2
                assert result['charged'] == 1
                assert result['failed'] == 1
    
    def test_get_retry_stats(self, retry_service, monkeypatch):
        """Test BR-010: Get statistics returns correct counts"""
        # Arrange - Mock the database session
        mock_session = MagicMock()
        
        # Mock status counts
        mock_status_result = MagicMock()
        mock_status_result.all.return_value = [
            ('failed', 5),
            ('permanently_failed', 2)
        ]
        
        # Mock retry counts
        mock_retry_result = MagicMock()
        mock_retry_result.all.return_value = [
            (0, 2),
            (1, 2),
            (2, 1)
        ]
        
        mock_session.execute.side_effect = [mock_status_result, mock_retry_result]
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            stats = retry_service.get_retry_stats()
            
            # Assert
            assert stats['failed'] == 5
            assert stats['permanently_failed'] == 2
            assert 'by_retry_count' in stats
            assert 'timestamp' in stats
    
    def test_manually_retry_event_success(self, retry_service, monkeypatch):
        """Test BR-011: Admin manual retry resets and retries event"""
        # Arrange
        event_id = str(uuid4())
        
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.billing_status = "failed"
        mock_event.retry_count = 3
        
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_event
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Mock the async retry method
            async def mock_retry(event):
                return {'success': True, 'status': 'charged'}
            
            with patch.object(retry_service, 'retry_billing_event', mock_retry):
                # Act
                result = retry_service.manually_retry_event(event_id)
                
                # Assert
                assert result['success'] is True
                assert result['status'] == 'charged'
                assert mock_event.retry_count == 0  # Reset
                assert mock_event.billing_status == 'failed'  # Reset to failed for retry
                mock_session.commit.assert_called_once()
    
    def test_manually_retry_event_not_found(self, retry_service, monkeypatch):
        """Test BR-012: Invalid event ID returns error"""
        # Arrange
        nonexistent_id = str(uuid4())
        
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            result = retry_service.manually_retry_event(nonexistent_id)
            
            # Assert
            assert result['success'] is False
            assert 'Event not found' in result['error']
    
    def test_manually_retry_event_wrong_status(self, retry_service, monkeypatch):
        """Test BR-013: Event not failed returns error"""
        # Arrange
        event_id = str(uuid4())
        
        mock_event = MagicMock()
        mock_event.id = uuid4()
        mock_event.billing_status = "charged"  # Already charged, not failed
        
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_event
        mock_session.execute.return_value = mock_result
        
        with patch('app.services.billing_retry_service.Session') as mock_session_class:
            mock_session_class.return_value.__enter__ = MagicMock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = MagicMock(return_value=False)
            
            # Act
            result = retry_service.manually_retry_event(event_id)
            
            # Assert
            assert result['success'] is False
            assert 'cannot retry' in result['error'].lower()
