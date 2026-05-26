# API Configuration Tests
# Tests for the new modular API configuration

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.api_config import APIConfigManager, PRD_API_CONFIG

client = TestClient(app)

def test_api_config_manager():
    """Test API configuration manager functionality"""
    # Test getting all PRD endpoints
    endpoints = APIConfigManager.get_prd_endpoints()
    assert len(endpoints) > 0
    
    # Test getting module endpoints
    system_endpoints = APIConfigManager.get_module_endpoints("system")
    assert len(system_endpoints) > 0
    
    # Test finding endpoint by path
    health_endpoint = APIConfigManager.get_endpoint_by_path("/system/health")
    assert health_endpoint is not None
    assert health_endpoint.method == "GET"
    
    # Test PRD endpoint detection
    assert APIConfigManager.is_prd_endpoint("/system/health") == True
    assert APIConfigManager.is_prd_endpoint("/legacy/endpoint") == False

def test_api_specification_endpoint():
    """Test API specification endpoint"""
    response = client.get("/api-spec")
    assert response.status_code == 200
    
    data = response.json()
    assert "api_version" in data
    assert "base_path" in data
    assert "modules" in data
    assert "total_endpoints" in data
    
    assert data["api_version"] == PRD_API_CONFIG.version
    assert data["base_path"] == PRD_API_CONFIG.base_path

def test_system_endpoints():
    """Test system monitoring endpoints"""
    # Test health check
    response = client.get("/system/health")
    assert response.status_code == 200
    
    # Test config endpoint
    response = client.get("/system/config")
    assert response.status_code == 200
    data = response.json()
    assert "app_name" in data
    assert "version" in data

def test_dynamic_routing():
    """Test that dynamic routes are properly registered"""
    # Test that PRD endpoints are accessible without /prd prefix
    response = client.get("/system/health")
    assert response.status_code == 200
    
    # Test legacy endpoints still work (backward compatibility)
    response = client.get("/health")
    assert response.status_code == 200

if __name__ == "__main__":
    pytest.main([__file__, "-v"])