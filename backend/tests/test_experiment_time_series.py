"""
Unit tests for Experiment Time Series Service

Tests the generation of daily time-series data for experiment charts.
"""

import pytest
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from unittest.mock import Mock, patch, MagicMock

from app.services.experiment_time_series_service import ExperimentTimeSeriesService
from app.models.experiment import ExperimentDailyStats, ExperimentTimeSeriesResponse


class TestExperimentTimeSeriesService:
    """Test time series data generation"""
    
    @pytest.fixture
    def sample_experiment_id(self):
        return uuid4()
    
    @pytest.fixture
    def sample_store_id(self):
        return uuid4()
    
    @pytest.fixture
    def mock_experiment_row(self, sample_store_id):
        """Mock experiment database row"""
        start_date = datetime.utcnow() - timedelta(days=7)
        return (
            uuid4(),  # id
            sample_store_id,  # store_id
            start_date,  # start_date
            None,  # end_date
            'running'  # status
        )
    
    @pytest.fixture
    def mock_orders_data(self):
        """Mock orders data for testing"""
        base_date = datetime.utcnow() - timedelta(days=7)
        orders = []
        
        # Generate orders for 7 days
        for day in range(7):
            date = base_date + timedelta(days=day)
            
            # Control group orders (10% of customers)
            for i in range(5):  # 5 control orders per day
                orders.append((
                    (date + timedelta(hours=i)).date(),  # order_date
                    f"control_customer_{day}_{i}",  # customer_id
                    100.0 + i * 10  # total_amount
                ))
            
            # Treatment group orders (90% of customers)
            for i in range(15):  # 15 treatment orders per day
                orders.append((
                    (date + timedelta(hours=i + 5)).date(),  # order_date
                    f"treatment_customer_{day}_{i}",  # customer_id
                    120.0 + i * 10  # total_amount
                ))
        
        return orders
    
    @pytest.mark.asyncio
    async def test_get_daily_stats_basic(self, sample_experiment_id, sample_store_id, mock_experiment_row, mock_orders_data):
        """Test basic daily stats retrieval"""
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            # Setup mock session
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment query
            mock_session.execute.return_value.fetchone.return_value = mock_experiment_row
            
            # Mock orders query
            mock_session.execute.return_value = mock_orders_data
            
            # Mock ControlGroupService
            def mock_is_control_group(customer_id, store_id):
                return customer_id.startswith('control_')
            
            with patch('app.services.experiment_time_series_service.ControlGroupService.is_control_group', 
                      side_effect=mock_is_control_group):
                
                result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
                
                assert result is not None
                assert result.experiment_id == str(sample_experiment_id)
                assert result.store_id == str(sample_store_id)
                assert len(result.days) == 8  # 7 days + today
    
    @pytest.mark.asyncio
    async def test_get_daily_stats_experiment_not_found(self, sample_experiment_id):
        """Test handling when experiment doesn't exist"""
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment not found
            mock_session.execute.return_value.fetchone.return_value = None
            
            result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
            
            assert result is None
    
    @pytest.mark.asyncio
    async def test_get_daily_stats_no_start_date(self, sample_experiment_id, sample_store_id):
        """Test handling when experiment has no start date"""
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment with no start date
            mock_session.execute.return_value.fetchone.return_value = (
                uuid4(), sample_store_id, None, None, 'draft'
            )
            
            result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
            
            assert result is None
    
    @pytest.mark.asyncio
    async def test_get_daily_stats_with_days_parameter(self, sample_experiment_id, sample_store_id, mock_experiment_row):
        """Test stats with specific days parameter"""
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            mock_session.execute.return_value.fetchone.return_value = mock_experiment_row
            mock_session.execute.return_value = []  # Empty orders
            
            result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id, days=3)
            
            assert result is not None
            # Should return 4 days (3 days back + today)
            assert len(result.days) == 4
    
    def test_generate_date_range(self):
        """Test date range generation"""
        start = datetime(2024, 1, 1, 12, 0, 0)
        end = datetime(2024, 1, 5, 12, 0, 0)
        
        dates = ExperimentTimeSeriesService._generate_date_range(start, end)
        
        assert len(dates) == 5
        assert dates[0] == "2024-01-01"
        assert dates[4] == "2024-01-05"
    
    def test_generate_date_range_single_day(self):
        """Test date range for single day"""
        start = datetime(2024, 1, 1, 12, 0, 0)
        end = datetime(2024, 1, 1, 18, 0, 0)
        
        dates = ExperimentTimeSeriesService._generate_date_range(start, end)
        
        assert len(dates) == 1
        assert dates[0] == "2024-01-01"
    
    @pytest.mark.asyncio
    async def test_control_group_classification(self, sample_experiment_id, sample_store_id):
        """Test correct control/treatment classification"""
        
        start_date = datetime.utcnow() - timedelta(days=1)
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment
            mock_session.execute.return_value.fetchone.return_value = (
                uuid4(), sample_store_id, start_date, None, 'running'
            )
            
            # Mock orders - mix of control and treatment
            today = datetime.utcnow().date()
            mock_orders = [
                (today, "customer_1", 100.0),
                (today, "customer_2", 150.0),
                (today, "customer_3", 200.0),
            ]
            mock_session.execute.return_value = mock_orders
            
            # Mock ControlGroupService to classify first customer as control
            call_count = 0
            def mock_is_control_group(customer_id, store_id):
                nonlocal call_count
                call_count += 1
                return call_count == 1  # First customer is control
            
            with patch('app.services.experiment_time_series_service.ControlGroupService.is_control_group',
                      side_effect=mock_is_control_group):
                
                result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
                
                assert result is not None
                today_stats = result.days[-1]  # Last day should be today
                assert today_stats.control_conversions == 1
                assert today_stats.treatment_conversions == 2
                assert today_stats.control_revenue == 100.0
                assert today_stats.treatment_revenue == 350.0
    
    @pytest.mark.asyncio
    async def test_empty_date_range(self, sample_experiment_id, sample_store_id):
        """Test handling of date range with no data"""
        
        start_date = datetime.utcnow() - timedelta(days=3)
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment
            mock_session.execute.return_value.fetchone.return_value = (
                uuid4(), sample_store_id, start_date, None, 'running'
            )
            
            # Mock empty orders
            mock_session.execute.return_value = []
            
            result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
            
            assert result is not None
            # Should still return days with zeros
            assert len(result.days) == 5  # 3 days + today + buffer
            for day in result.days:
                assert day.control_revenue == 0.0
                assert day.treatment_revenue == 0.0
                assert day.control_conversions == 0
                assert day.treatment_conversions == 0
    
    @pytest.mark.asyncio
    async def test_missing_dates_filled(self, sample_experiment_id, sample_store_id):
        """Test that missing dates are filled with zeros"""
        
        start_date = datetime.utcnow() - timedelta(days=5)
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment
            mock_session.execute.return_value.fetchone.return_value = (
                uuid4(), sample_store_id, start_date, None, 'running'
            )
            
            # Mock orders - only for day 1 and day 5
            today = datetime.utcnow().date()
            day1 = today - timedelta(days=4)
            day5 = today
            mock_orders = [
                (day1, "customer_1", 100.0),
                (day5, "customer_2", 200.0),
            ]
            mock_session.execute.return_value = mock_orders
            
            with patch('app.services.experiment_time_series_service.ControlGroupService.is_control_group',
                      return_value=False):
                
                result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
                
                assert result is not None
                # All days should be present
                assert len(result.days) == 7  # 5 days + buffer
                
                # Check that middle days have zeros
                middle_day = result.days[3]
                assert middle_day.control_revenue == 0.0
                assert middle_day.treatment_revenue == 0.0
    
    @pytest.mark.asyncio
    async def test_unique_user_counting(self, sample_experiment_id, sample_store_id):
        """Test that unique users are counted correctly per day"""
        
        start_date = datetime.utcnow() - timedelta(days=1)
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment
            mock_session.execute.return_value.fetchone.return_value = (
                uuid4(), sample_store_id, start_date, None, 'running'
            )
            
            # Mock orders - same customer multiple orders
            today = datetime.utcnow().date()
            mock_orders = [
                (today, "same_customer", 100.0),
                (today, "same_customer", 150.0),
                (today, "same_customer", 200.0),
            ]
            mock_session.execute.return_value = mock_orders
            
            with patch('app.services.experiment_time_series_service.ControlGroupService.is_control_group',
                      return_value=False):
                
                result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
                
                assert result is not None
                today_stats = result.days[-1]
                # Should count as 1 unique user but 3 conversions
                assert today_stats.treatment_users == 1
                assert today_stats.treatment_conversions == 3
                assert today_stats.treatment_revenue == 450.0
    
    @pytest.mark.asyncio
    async def test_error_handling(self, sample_experiment_id):
        """Test error handling"""
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock database error
            mock_session.execute.side_effect = Exception("Database error")
            
            result = await ExperimentTimeSeriesService.get_daily_stats(sample_experiment_id)
            
            assert result is None
    
    @pytest.mark.asyncio
    async def test_get_experiment_time_series_for_response(self, sample_experiment_id, sample_store_id):
        """Test helper method for getting just the daily stats list"""
        
        start_date = datetime.utcnow() - timedelta(days=2)
        
        with patch('app.services.experiment_time_series_service.Session') as mock_session_class:
            mock_session = MagicMock()
            mock_session_class.return_value.__enter__ = Mock(return_value=mock_session)
            mock_session_class.return_value.__exit__ = Mock(return_value=False)
            
            # Mock experiment
            mock_session.execute.return_value.fetchone.return_value = (
                uuid4(), sample_store_id, start_date, None, 'running'
            )
            
            # Mock empty orders
            mock_session.execute.return_value = []
            
            result = await ExperimentTimeSeriesService.get_experiment_time_series_for_response(
                sample_experiment_id, days=2
            )
            
            assert result is not None
            assert isinstance(result, list)
            assert len(result) == 3  # 2 days + today
            assert all(isinstance(day, ExperimentDailyStats) for day in result)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])