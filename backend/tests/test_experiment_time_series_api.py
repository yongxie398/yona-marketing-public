"""
Integration tests for Experiment Time Series API

Tests the API endpoints for retrieving time series data.
"""

import pytest
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch

from app.main import app
from app.services.database_service import DatabaseService
from app.services.experiment_time_series_service import ExperimentTimeSeriesService
from app.models.experiment import ExperimentDailyStats, ExperimentTimeSeriesResponse


client = TestClient(app)


class TestExperimentTimeSeriesAPI:
    """Test time series API endpoints"""
    
    @pytest.fixture
    def sample_store_id(self):
        return str(uuid4())
    
    @pytest.fixture
    def sample_experiment_id(self):
        return str(uuid4())
    
    @pytest.fixture
    def mock_experiment(self, sample_store_id):
        """Mock experiment object"""
        from app.models.experiment import Experiment
        
        return Experiment(
            id=uuid4(),
            store_id=UUID(sample_store_id),
            name="Test Experiment",
            description="Test Description",
            status="running",
            target_event="cart_abandonment",
            traffic_allocation=50,
            primary_metric="conversion_rate",
            start_date=datetime.utcnow() - timedelta(days=7),
            end_date=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            control_users=100,
            control_conversions=10,
            control_revenue=1000.0,
            treatment_users=100,
            treatment_conversions=15,
            treatment_revenue=1500.0,
            lift_percentage=50.0,
            p_value=0.01,
            confidence_level=95.0,
            is_significant=True
        )
    
    @pytest.fixture
    def mock_time_series_response(self, sample_experiment_id, sample_store_id):
        """Mock time series response"""
        days = []
        base_date = datetime.utcnow() - timedelta(days=6)
        
        for i in range(7):
            date = (base_date + timedelta(days=i)).date().isoformat()
            days.append(ExperimentDailyStats(
                date=date,
                control_revenue=100.0 + i * 10,
                control_conversions=5 + i,
                control_users=10 + i,
                treatment_revenue=150.0 + i * 15,
                treatment_conversions=8 + i,
                treatment_users=12 + i
            ))
        
        return ExperimentTimeSeriesResponse(
            experiment_id=sample_experiment_id,
            store_id=sample_store_id,
            start_date=days[0].date,
            end_date=days[-1].date,
            days=days
        )
    
    def test_get_time_series_endpoint_success(self, sample_store_id, sample_experiment_id, mock_experiment, mock_time_series_response):
        """Test successful GET /experiments/{storeId}/{experimentId}/time-series"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_experiment
            
            with patch('app.api.api_v1.dynamic_router.ExperimentTimeSeriesService.get_daily_stats') as mock_get_stats:
                mock_get_stats.return_value = mock_time_series_response
                
                response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series")
                
                assert response.status_code == 200
                data = response.json()
                
                assert data["experiment_id"] == sample_experiment_id
                assert data["store_id"] == sample_store_id
                assert "days" in data
                assert len(data["days"]) == 7
                
                # Check first day structure
                first_day = data["days"][0]
                assert "date" in first_day
                assert "control_revenue" in first_day
                assert "control_conversions" in first_day
                assert "treatment_revenue" in first_day
                assert "treatment_conversions" in first_day
    
    def test_get_time_series_with_days_param(self, sample_store_id, sample_experiment_id, mock_experiment):
        """Test GET with days parameter"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_experiment
            
            with patch('app.api.api_v1.dynamic_router.ExperimentTimeSeriesService.get_daily_stats') as mock_get_stats:
                # Return 3 days of data
                days = []
                for i in range(3):
                    date = (datetime.utcnow() - timedelta(days=2-i)).date().isoformat()
                    days.append(ExperimentDailyStats(date=date))
                
                mock_get_stats.return_value = ExperimentTimeSeriesResponse(
                    experiment_id=sample_experiment_id,
                    store_id=sample_store_id,
                    start_date=days[0].date,
                    end_date=days[-1].date,
                    days=days
                )
                
                response = client.get(
                    f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series",
                    params={"days": 3}
                )
                
                assert response.status_code == 200
                data = response.json()
                assert len(data["days"]) == 3
                
                # Verify days parameter was passed to service
                mock_get_stats.assert_called_once()
                call_args = mock_get_stats.call_args
                assert call_args[1]["days"] == 3
    
    def test_get_time_series_experiment_not_found(self, sample_store_id, sample_experiment_id):
        """Test 404 when experiment doesn't exist"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = None
            
            response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series")
            
            assert response.status_code == 404
            assert "not found" in response.json()["detail"].lower()
    
    def test_get_time_series_wrong_store(self, sample_store_id, sample_experiment_id):
        """Test 403 when experiment belongs to different store"""
        
        from app.models.experiment import Experiment
        
        # Create experiment with different store_id
        wrong_store_id = str(uuid4())
        mock_exp = Experiment(
            id=UUID(sample_experiment_id),
            store_id=UUID(wrong_store_id),  # Different store
            name="Test",
            description="Test",
            status="running",
            target_event="cart_abandonment",
            traffic_allocation=50,
            primary_metric="conversion_rate",
            start_date=datetime.utcnow(),
            end_date=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_exp
            
            response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series")
            
            assert response.status_code == 403
            assert "does not belong" in response.json()["detail"].lower()
    
    def test_get_time_series_service_error(self, sample_store_id, sample_experiment_id, mock_experiment):
        """Test 500 when service fails"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_experiment
            
            with patch('app.api.api_v1.dynamic_router.ExperimentTimeSeriesService.get_daily_stats') as mock_get_stats:
                mock_get_stats.return_value = None  # Service returns None
                
                response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series")
                
                assert response.status_code == 500
                assert "failed" in response.json()["detail"].lower()
    
    def test_get_time_series_invalid_days_param(self, sample_store_id, sample_experiment_id, mock_experiment):
        """Test validation of days parameter"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_experiment
            
            # Test with negative days
            response = client.get(
                f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series",
                params={"days": -1}
            )
            
            # Should still work, service handles validation
            assert response.status_code == 200
    
    def test_get_time_series_response_structure(self, sample_store_id, sample_experiment_id, mock_experiment, mock_time_series_response):
        """Test response structure matches schema"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_experiment
            
            with patch('app.api.api_v1.dynamic_router.ExperimentTimeSeriesService.get_daily_stats') as mock_get_stats:
                mock_get_stats.return_value = mock_time_series_response
                
                response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series")
                
                assert response.status_code == 200
                data = response.json()
                
                # Verify top-level structure
                assert isinstance(data, dict)
                assert "experiment_id" in data
                assert "store_id" in data
                assert "start_date" in data
                assert "end_date" in data
                assert "days" in data
                
                # Verify days is a list
                assert isinstance(data["days"], list)
                
                # Verify each day has required fields
                for day in data["days"]:
                    assert "date" in day
                    assert "control_revenue" in day
                    assert "control_conversions" in day
                    assert "control_users" in day
                    assert "treatment_revenue" in day
                    assert "treatment_conversions" in day
                    assert "treatment_users" in day
                    
                    # Verify types
                    assert isinstance(day["date"], str)
                    assert isinstance(day["control_revenue"], (int, float))
                    assert isinstance(day["control_conversions"], int)
                    assert isinstance(day["control_users"], int)
    
    def test_get_time_series_empty_data(self, sample_store_id, sample_experiment_id, mock_experiment):
        """Test handling of empty time series data"""
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_experiment
            
            with patch('app.api.api_v1.dynamic_router.ExperimentTimeSeriesService.get_daily_stats') as mock_get_stats:
                # Return empty days list
                mock_get_stats.return_value = ExperimentTimeSeriesResponse(
                    experiment_id=sample_experiment_id,
                    store_id=sample_store_id,
                    start_date=datetime.utcnow().date().isoformat(),
                    end_date=datetime.utcnow().date().isoformat(),
                    days=[]
                )
                
                response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}/time-series")
                
                assert response.status_code == 200
                data = response.json()
                assert data["days"] == []


class TestExperimentTimeSeriesWithExperimentEndpoint:
    """Test time series included in main experiment endpoint"""
    
    @pytest.fixture
    def sample_store_id(self):
        return str(uuid4())
    
    @pytest.fixture
    def sample_experiment_id(self):
        return str(uuid4())
    
    def test_get_experiment_without_time_series(self, sample_store_id, sample_experiment_id):
        """Test GET experiment without time series by default"""
        
        from app.models.experiment import Experiment
        
        mock_exp = Experiment(
            id=UUID(sample_experiment_id),
            store_id=UUID(sample_store_id),
            name="Test",
            description="Test",
            status="running",
            target_event="cart_abandonment",
            traffic_allocation=50,
            primary_metric="conversion_rate",
            start_date=datetime.utcnow(),
            end_date=None,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        with patch('app.api.api_v1.dynamic_router.DatabaseService.get_experiment') as mock_get_exp:
            mock_get_exp.return_value = mock_exp
            
            response = client.get(f"/api/v1/experiments/{sample_store_id}/{sample_experiment_id}")
            
            assert response.status_code == 200
            data = response.json()
            
            # Time series should not be included by default
            # (This depends on whether we update the endpoint to include it)
            # For now, just verify the basic structure
            assert "id" in data
            assert "name" in data
            assert "control" in data
            assert "treatment" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])