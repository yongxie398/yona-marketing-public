"""
Unit Tests for Customer Activity Tracking

Tests the ActivityFeedService.record_customer_activity() method
and EventProcessor integration.
"""

import pytest
import asyncio
from datetime import datetime, timezone
from unittest.mock import Mock, patch, AsyncMock, MagicMock, call
from uuid import uuid4, UUID

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.services.activity_feed_service import ActivityFeedService
from app.services.event_processor import EventProcessor, EventType


class TestRecordCustomerActivity:
    """Test ActivityFeedService.record_customer_activity() method"""

    @pytest.fixture
    def customer_id(self):
        """Generate a test customer ID"""
        return uuid4()

    def _setup_mock_session(self, mock_session_class, customer_id):
        """Helper method to setup mock Session"""
        mock_session = Mock()
        mock_result = Mock()
        mock_result.fetchone.return_value = (str(customer_id),)
        mock_session.execute.return_value = mock_result
        mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
        mock_session_class.return_value.__exit__ = Mock(return_value=False)
        return mock_session

    def _get_sql_text_from_calls(self, mock_session):
        """Extract SQL text from mock calls - handles both string and TextClause objects"""
        sql_texts = []
        for call in mock_session.execute.call_args_list:
            args = call.args if call.args else call[0] if call else []
            if args:
                first_arg = args[0]
                # Handle both string and TextClause objects
                sql_texts.append(str(first_arg))
        return sql_texts

    @pytest.mark.asyncio
    async def test_record_product_view_activity(self, customer_id):
        """Test that product_view updates last_activity_at only"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            # Call method
            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="product_view",
                activity_data={"event_id": str(uuid4())}
            )

            # Verify last_activity_at was updated
            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            # Verify last_order_at was NOT updated
            assert not any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_add_to_cart_activity(self, customer_id):
        """Test that add_to_cart updates last_activity_at only"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="add_to_cart",
                activity_data={"event_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert not any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_cart_updated_activity(self, customer_id):
        """Test that cart_updated updates last_activity_at only"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="cart_updated",
                activity_data={"event_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert not any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_checkout_started_activity(self, customer_id):
        """Test that checkout_started updates last_activity_at only"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="checkout_started",
                activity_data={"event_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert not any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_purchase_completed_activity(self, customer_id):
        """Test that purchase_completed updates BOTH last_activity_at AND last_order_at"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="purchase_completed",
                activity_data={"event_id": str(uuid4()), "order_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_order_created_activity(self, customer_id):
        """Test that order_created updates BOTH last_activity_at AND last_order_at"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="order_created",
                activity_data={"event_id": str(uuid4()), "order_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_email_open_activity(self, customer_id):
        """Test that email_open updates last_activity_at only"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="email_open",
                activity_data={"event_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert not any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_record_email_click_activity(self, customer_id):
        """Test that email_click updates last_activity_at only"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = self._setup_mock_session(mock_session_class, customer_id)

            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="email_click",
                activity_data={"event_id": str(uuid4())}
            )

            sql_texts = self._get_sql_text_from_calls(mock_session)
            assert any("last_activity_at" in sql for sql in sql_texts)
            assert not any("last_order_at" in sql for sql in sql_texts)

    @pytest.mark.asyncio
    async def test_invalid_activity_type(self, customer_id):
        """Test that invalid activity types are rejected"""
        with patch('app.services.activity_feed_service.logger') as mock_logger:
            await ActivityFeedService.record_customer_activity(
                customer_id=customer_id,
                activity_type="invalid_activity",
                activity_data={}
            )

            mock_logger.warning.assert_called_once()
            assert "Invalid activity type" in mock_logger.warning.call_args[0][0]

    @pytest.mark.asyncio
    async def test_valid_activity_types_checkout_updated_and_customer_created(self, customer_id):
        """Test that checkout_updated and customer_created are accepted as valid activity types"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = Mock()
            mock_result = Mock()
            mock_result.fetchone.return_value = None
            mock_session.execute.return_value = mock_result
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)

            with patch('app.services.activity_feed_service.logger') as mock_logger:
                for activity_type in ["checkout_updated", "customer_created"]:
                    await ActivityFeedService.record_customer_activity(
                        customer_id=customer_id,
                        activity_type=activity_type,
                        activity_data={}
                    )

                invalid_calls = [
                    call for call in mock_logger.warning.call_args_list
                    if "Invalid activity type" in call[0][0]
                ]
                assert len(invalid_calls) == 0

    @pytest.mark.asyncio
    async def test_customer_not_found(self, customer_id):
        """Test handling when customer doesn't exist"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session = Mock()
            mock_result = Mock()
            mock_result.fetchone.return_value = None  # Customer not found
            mock_session.execute.return_value = mock_result
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)

            with patch('app.services.activity_feed_service.logger') as mock_logger:
                await ActivityFeedService.record_customer_activity(
                    customer_id=customer_id,
                    activity_type="product_view",
                    activity_data={}
                )

                mock_logger.warning.assert_called_once()
                assert "Customer not found" in mock_logger.warning.call_args[0][0]

    @pytest.mark.asyncio
    async def test_database_error_handling(self, customer_id):
        """Test that database errors are handled gracefully"""
        with patch('app.services.activity_feed_service.Session') as mock_session_class:
            mock_session_class.side_effect = Exception("Database connection error")

            with patch('app.services.activity_feed_service.logger') as mock_logger:
                # Should not raise exception
                await ActivityFeedService.record_customer_activity(
                    customer_id=customer_id,
                    activity_type="product_view",
                    activity_data={}
                )

                mock_logger.error.assert_called_once()


class TestEventProcessorActivityTracking:
    """Test EventProcessor integration with activity tracking"""

    @pytest.fixture
    def event_processor(self):
        """Create EventProcessor with mock db service"""
        mock_db = Mock()
        return EventProcessor(mock_db)

    @pytest.fixture
    def store_id(self):
        return str(uuid4())

    @pytest.fixture
    def customer_id(self):
        return str(uuid4())

    @pytest.mark.asyncio
    async def test_activity_tracking_called_for_product_view(self, event_processor, store_id, customer_id):
        """Test that product_view events trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'product_view',
            'customer_id': customer_id,
            'payload': {'product_id': 'prod_123'}
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'get_customer_by_external_id', new_callable=AsyncMock) as mock_get_customer:
                with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                    with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                        # Setup mocks
                        mock_get_store.return_value = Mock(id=store_id, status='active')
                        mock_get_customer.return_value = Mock(id=customer_id, email='test@example.com')
                        mock_create_event.return_value = Mock(
                            id=uuid4(),
                            event_type='product_view',
                            customer_id=customer_id
                        )

                        # Call process_event
                        await event_processor.process_event(event_data, store_id)

                        # Verify activity was recorded
                        mock_record.assert_called_once()
                        call_args = mock_record.call_args[1]
                        assert call_args['activity_type'] == 'product_view'

    @pytest.mark.asyncio
    async def test_activity_tracking_called_for_add_to_cart(self, event_processor, store_id, customer_id):
        """Test that add_to_cart events trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'add_to_cart',
            'customer_id': customer_id,
            'payload': {'product_id': 'prod_123', 'quantity': 1}
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'get_customer_by_external_id', new_callable=AsyncMock) as mock_get_customer:
                with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                    with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                        # Setup mocks
                        mock_get_store.return_value = Mock(id=store_id, status='active')
                        mock_get_customer.return_value = Mock(id=customer_id, email='test@example.com')
                        mock_create_event.return_value = Mock(
                            id=uuid4(),
                            event_type='add_to_cart',
                            customer_id=customer_id
                        )

                        # Call process_event
                        await event_processor.process_event(event_data, store_id)

                        # Verify activity was recorded
                        mock_record.assert_called_once()
                        call_args = mock_record.call_args[1]
                        assert call_args['activity_type'] == 'add_to_cart'

    @pytest.mark.asyncio
    async def test_activity_tracking_called_for_checkout_started(self, event_processor, store_id, customer_id):
        """Test that checkout_started events trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'checkout_started',
            'customer_id': customer_id,
            'payload': {'cart_token': 'cart_123'}
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'get_customer_by_external_id', new_callable=AsyncMock) as mock_get_customer:
                with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                    with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                        # Setup mocks
                        mock_get_store.return_value = Mock(id=store_id, status='active')
                        mock_get_customer.return_value = Mock(id=customer_id, email='test@example.com')
                        mock_create_event.return_value = Mock(
                            id=uuid4(),
                            event_type='checkout_started',
                            customer_id=customer_id
                        )

                        # Call process_event
                        await event_processor.process_event(event_data, store_id)

                        # Verify activity was recorded
                        mock_record.assert_called_once()
                        call_args = mock_record.call_args[1]
                        assert call_args['activity_type'] == 'checkout_started'

    @pytest.mark.asyncio
    async def test_activity_tracking_called_for_purchase(self, event_processor, store_id, customer_id):
        """Test that purchase_completed events trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'purchase_completed',
            'customer_id': customer_id,
            'payload': {'order': {'id': 'order_123', 'total_price': '100.00'}}
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'get_customer_by_external_id', new_callable=AsyncMock) as mock_get_customer:
                with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                    with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                        with patch.object(event_processor, '_create_order_from_webhook', new_callable=AsyncMock) as mock_create_order:
                            # Setup mocks
                            mock_get_store.return_value = Mock(id=store_id, status='active')
                            mock_get_customer.return_value = Mock(id=customer_id, email='test@example.com')
                            mock_create_event.return_value = Mock(
                                id=uuid4(),
                                event_type='purchase_completed',
                                customer_id=customer_id
                            )
                            mock_create_order.return_value = Mock(id=uuid4())

                            # Call process_event
                            await event_processor.process_event(event_data, store_id)

                            # Verify activity was recorded
                            mock_record.assert_called_once()
                            call_args = mock_record.call_args[1]
                            assert call_args['activity_type'] == 'purchase_completed'

    @pytest.mark.asyncio
    async def test_no_activity_tracking_without_customer(self, event_processor, store_id):
        """Test that events without customer_id don't trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'product_view',
            'payload': {'product_id': 'prod_123'}
            # No customer_id
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                    # Setup mocks
                    mock_get_store.return_value = Mock(id=store_id, status='active')
                    mock_create_event.return_value = Mock(
                        id=uuid4(),
                        event_type='product_view',
                        customer_id=None
                    )

                    # Call process_event
                    await event_processor.process_event(event_data, store_id)

                    # Verify activity was NOT recorded (no customer)
                    mock_record.assert_not_called()

    @pytest.mark.asyncio
    async def test_activity_tracking_not_called_for_customer_created(self, event_processor, store_id):
        """Test that customer_created events don't trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'customer_created',
            'customer_id': str(uuid4()),
            'payload': {'customer': {'email': 'test@example.com'}}
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'get_customer_by_external_id', new_callable=AsyncMock) as mock_get_customer:
                with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                    with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                        # Setup mocks
                        mock_get_store.return_value = Mock(id=store_id, status='active')
                        mock_get_customer.return_value = Mock(id=uuid4(), email='test@example.com')
                        mock_create_event.return_value = Mock(
                            id=uuid4(),
                            event_type='customer_created',
                            customer_id=uuid4()
                        )

                        # Call process_event
                        await event_processor.process_event(event_data, store_id)

                        # Verify activity was NOT recorded (customer_created not in mapping)
                        mock_record.assert_not_called()

    @pytest.mark.asyncio
    async def test_activity_tracking_not_called_for_shop_updated(self, event_processor, store_id):
        """Test that shop_updated events don't trigger activity tracking"""
        event_data = {
            'id': str(uuid4()),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'verb': 'shop_updated',
            'payload': {'shop': {'name': 'Test Store'}}
        }

        with patch.object(event_processor.db, 'get_store', new_callable=AsyncMock) as mock_get_store:
            with patch.object(event_processor.db, 'create_event', new_callable=AsyncMock) as mock_create_event:
                with patch('app.services.activity_feed_service.ActivityFeedService.record_customer_activity', new_callable=AsyncMock) as mock_record:
                    # Setup mocks
                    mock_get_store.return_value = Mock(id=store_id, status='active')
                    mock_create_event.return_value = Mock(
                        id=uuid4(),
                        event_type='shop_updated',
                        customer_id=None
                    )

                    # Call process_event
                    await event_processor.process_event(event_data, store_id)

                    # Verify activity was NOT recorded (shop_updated not in mapping)
                    mock_record.assert_not_called()
