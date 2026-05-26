"""
Tests for ReEngagementTriggerService

This module tests the re-engagement trigger service functionality including:
- Inactive customer identification
- Eligibility checking
- Campaign scheduling
"""

import pytest
import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from uuid import uuid4

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.services.re_engagement_trigger_service import ReEngagementTriggerService


class TestReEngagementTriggerService:
    """Test the ReEngagementTriggerService"""

    @pytest.fixture
    def service(self):
        """Create a fresh service instance for each test"""
        return ReEngagementTriggerService()

    @pytest.mark.asyncio
    async def test_get_inactive_customers(self, service):
        """Test querying for inactive customers"""
        # Mock database query
        with patch('app.services.re_engagement_trigger_service.Session') as mock_session:
            mock_result = Mock()
            mock_result.fetchall.return_value = [
                (
                    uuid4(),  # id
                    uuid4(),  # store_id
                    "test@example.com",  # email
                    "John",  # first_name
                    "Doe",  # last_name
                    True,  # email_opt_in
                    datetime.now(timezone.utc) - timedelta(days=35),  # last_activity_at
                    datetime.now(timezone.utc) - timedelta(days=40),  # last_order_at
                    35,  # days_since_last_order
                    "test-store.myshopify.com",  # store_domain
                    "Test Store",  # store_name
                    "token123"  # store_access_token
                )
            ]
            mock_conn = Mock()
            mock_conn.execute.return_value = mock_result
            mock_session.return_value.__enter__ = Mock(return_value=mock_conn)
            mock_session.return_value.__exit__ = Mock(return_value=False)

            customers = await service._get_inactive_customers()

            assert len(customers) == 1
            assert customers[0]["email"] == "test@example.com"
            assert customers[0]["first_name"] == "John"
            assert customers[0]["days_since_last_order"] == 35
            assert customers[0]["email_opt_in"] is True

    @pytest.mark.asyncio
    async def test_get_inactive_customers_empty_result(self, service):
        """Test querying when no inactive customers exist"""
        with patch('app.services.re_engagement_trigger_service.Session') as mock_session:
            mock_result = Mock()
            mock_result.fetchall.return_value = []
            mock_conn = Mock()
            mock_conn.execute.return_value = mock_result
            mock_session.return_value.__enter__ = Mock(return_value=mock_conn)
            mock_session.return_value.__exit__ = Mock(return_value=False)

            customers = await service._get_inactive_customers()

            assert len(customers) == 0

    @pytest.mark.asyncio
    async def test_is_eligible_valid_customer(self, service):
        """Test eligibility checking with valid customer"""
        customer = {
            "id": str(uuid4()),
            "email": "test@example.com",
            "email_opt_in": True,
            "store_id": str(uuid4())
        }

        with patch('app.services.re_engagement_trigger_service.db_service') as mock_db:
            mock_store = Mock()
            mock_store.status = "active"
            mock_db.get_store = AsyncMock(return_value=mock_store)

            eligible = await service._is_eligible(customer)

            assert eligible is True

    @pytest.mark.asyncio
    async def test_is_eligible_no_email(self, service):
        """Test eligibility checking - customer without email"""
        customer = {
            "id": str(uuid4()),
            "email": "",
            "email_opt_in": True,
            "store_id": str(uuid4())
        }

        eligible = await service._is_eligible(customer)
        assert eligible is False

    @pytest.mark.asyncio
    async def test_is_eligible_not_opted_in(self, service):
        """Test eligibility checking - customer not opted in"""
        customer = {
            "id": str(uuid4()),
            "email": "test@example.com",
            "email_opt_in": False,
            "store_id": str(uuid4())
        }

        eligible = await service._is_eligible(customer)
        assert eligible is False

    @pytest.mark.asyncio
    async def test_is_eligible_inactive_store(self, service):
        """Test eligibility checking - inactive store"""
        customer = {
            "id": str(uuid4()),
            "email": "test@example.com",
            "email_opt_in": True,
            "store_id": str(uuid4())
        }

        with patch('app.services.re_engagement_trigger_service.db_service') as mock_db:
            mock_store = Mock()
            mock_store.status = "uninstalled"
            mock_db.get_store = AsyncMock(return_value=mock_store)

            eligible = await service._is_eligible(customer)
            assert eligible is False

    @pytest.mark.asyncio
    async def test_process_customer_success(self, service):
        """Test processing a single customer - success case"""
        customer = {
            "id": str(uuid4()),
            "store_id": str(uuid4()),
            "email": "test@example.com",
            "first_name": "John",
            "last_name": "Doe",
            "email_opt_in": True,
            "store_domain": "test-store.myshopify.com",
            "store_name": "Test Store",
            "store_access_token": "token123",
            "days_since_last_order": 35,
            "last_activity_at": datetime.now(timezone.utc) - timedelta(days=35)
        }

        with patch.object(service, '_is_eligible', return_value=True):
            with patch('app.services.re_engagement_trigger_service.campaign_scheduler') as mock_scheduler:
                mock_scheduler.schedule_campaign = AsyncMock(return_value=str(uuid4()))

                result = await service._process_customer(customer)

                assert result == "triggered"
                mock_scheduler.schedule_campaign.assert_called_once()

                # Verify the call arguments
                call_args = mock_scheduler.schedule_campaign.call_args
                assert call_args[1]['store_id'] == customer['store_id']
                assert call_args[1]['customer_id'] == customer['id']
                assert call_args[1]['campaign_type'] == "re_engagement"

    @pytest.mark.asyncio
    async def test_process_customer_not_eligible(self, service):
        """Test processing a single customer - not eligible"""
        customer = {
            "id": str(uuid4()),
            "store_id": str(uuid4()),
            "email": "test@example.com",
            "first_name": "John",
            "email_opt_in": True
        }

        with patch.object(service, '_is_eligible', return_value=False):
            result = await service._process_customer(customer)
            assert result == "skipped"

    @pytest.mark.asyncio
    async def test_process_customer_schedule_failure(self, service):
        """Test processing a single customer - schedule failure"""
        customer = {
            "id": str(uuid4()),
            "store_id": str(uuid4()),
            "email": "test@example.com",
            "first_name": "John",
            "email_opt_in": True,
            "store_domain": "test-store.myshopify.com",
            "store_name": "Test Store",
            "store_access_token": "token123"
        }

        with patch.object(service, '_is_eligible', return_value=True):
            with patch('app.services.re_engagement_trigger_service.campaign_scheduler') as mock_scheduler:
                mock_scheduler.schedule_campaign = AsyncMock(return_value=None)

                result = await service._process_customer(customer)

                assert result == "skipped"

    def test_build_context(self, service):
        """Test context building for campaign"""
        customer = {
            "id": str(uuid4()),
            "store_id": str(uuid4()),
            "email": "test@example.com",
            "first_name": "John",
            "last_name": "Doe",
            "email_opt_in": True,
            "store_domain": "test-store.myshopify.com",
            "store_name": "Test Store",
            "store_access_token": "token123",
            "days_since_last_order": 35,
            "last_activity_at": datetime.now(timezone.utc) - timedelta(days=35)
        }

        context = service._build_context(customer)

        assert context["customer"]["id"] == customer["id"]
        assert context["customer"]["email"] == customer["email"]
        assert context["customer"]["first_name"] == customer["first_name"]
        assert context["store"]["id"] == customer["store_id"]
        assert context["store"]["name"] == customer["store_name"]
        assert context["trigger_event"]["event_type"] == "re_engagement_trigger"
        assert context["trigger_event"]["verb"] == "re_engagement"
        assert context["decision"]["decision_type"] == "send"
        assert context["decision"]["campaign_type"] == "re_engagement"

    def test_should_run_first_time(self, service):
        """Test _should_run when service has never run"""
        service.last_run_at = None
        assert service._should_run() is True

    def test_should_run_after_interval(self, service):
        """Test _should_run when interval has passed"""
        service.last_run_at = datetime.now(timezone.utc) - timedelta(hours=25)
        service.interval_hours = 24
        assert service._should_run() is True

    def test_should_run_before_interval(self, service):
        """Test _should_run when interval has not passed"""
        service.last_run_at = datetime.now(timezone.utc) - timedelta(hours=12)
        service.interval_hours = 24
        assert service._should_run() is False

    @pytest.mark.asyncio
    async def test_process_inactive_customers(self, service):
        """Test main processing loop"""
        mock_customers = [
            {
                "id": str(uuid4()),
                "store_id": str(uuid4()),
                "email": f"test{i}@example.com",
                "first_name": f"User{i}",
                "email_opt_in": True,
                "store_domain": "test-store.myshopify.com",
                "store_name": "Test Store",
                "store_access_token": "token123"
            }
            for i in range(3)
        ]

        with patch.object(service, '_get_inactive_customers', return_value=mock_customers):
            with patch.object(service, '_process_customer') as mock_process:
                mock_process.side_effect = ["triggered", "skipped", "triggered"]

                await service._process_inactive_customers()

                assert mock_process.call_count == 3

    @pytest.mark.asyncio
    async def test_process_inactive_customers_empty(self, service):
        """Test main processing loop with no customers"""
        with patch.object(service, '_get_inactive_customers', return_value=[]):
            # Should complete without errors
            await service._process_inactive_customers()

    @pytest.mark.asyncio
    async def test_service_run_loop(self, service):
        """Test the main service run loop"""
        service.interval_hours = 0.001  # 3.6 seconds for testing

        with patch.object(service, '_process_inactive_customers') as mock_process:
            # Run for a short time then stop
            async def stop_after_delay():
                await asyncio.sleep(0.1)
                service.stop()

            # Start the service and stop it after a delay
            asyncio.create_task(stop_after_delay())
            await service.run()

            # Should have processed at least once
            assert mock_process.called

    def test_service_stop(self, service):
        """Test stopping the service"""
        service.running = True
        service.stop()
        assert service.running is False


class TestReEngagementTriggerServiceIntegration:
    """Integration tests for ReEngagementTriggerService"""

    @pytest.fixture
    def service(self):
        return ReEngagementTriggerService()

    @pytest.mark.asyncio
    async def test_full_flow(self, service):
        """Test the full flow from query to schedule"""
        # This test mocks all external dependencies to test the full flow

        mock_customer = {
            "id": str(uuid4()),
            "store_id": str(uuid4()),
            "email": "integration@test.com",
            "first_name": "Integration",
            "last_name": "Test",
            "email_opt_in": True,
            "store_domain": "test-store.myshopify.com",
            "store_name": "Test Store",
            "store_access_token": "token123",
            "days_since_last_order": 35,
            "last_activity_at": datetime.now(timezone.utc) - timedelta(days=35)
        }

        # Mock all external calls
        with patch.object(service, '_get_inactive_customers', return_value=[mock_customer]):
            with patch('app.services.re_engagement_trigger_service.db_service') as mock_db:
                mock_store = Mock()
                mock_store.status = "active"
                mock_db.get_store = AsyncMock(return_value=mock_store)

                with patch('app.services.re_engagement_trigger_service.campaign_scheduler') as mock_scheduler:
                    mock_scheduler.schedule_campaign = AsyncMock(return_value=str(uuid4()))

                    # Run the processing
                    await service._process_inactive_customers()

                    # Verify the campaign was scheduled
                    mock_scheduler.schedule_campaign.assert_called_once()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
