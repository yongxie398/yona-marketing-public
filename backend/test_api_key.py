#!/usr/bin/env python3
"""
Script to test API key authentication for AI endpoints
"""

import requests
from app.core.config import settings

def test_api_key_authentication():
    """Test API key authentication scenarios"""
    base_url = f"http://localhost:8000{settings.API_V1_STR}"
    ai_endpoint = f"{base_url}/generate"
    valid_api_key = settings.AI_SERVICE_API_KEY
    invalid_api_key = "invalid-api-key-123"
    
    # Test data
    test_data = {
        "prompt_template": "Hello {{name}}",
        "variables": {"name": "World"}
    }
    
    print("=== Testing API Key Authentication ===")
    print(f"Base URL: {base_url}")
    print(f"Valid API Key: {valid_api_key}")
    print()
    
    # Test 1: No API key
    print("Test 1: Request without API key")
    try:
        response = requests.post(ai_endpoint, json=test_data, params={"tenant_id": 1})
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
        print(f"Expected: 401 Unauthorized")
    except Exception as e:
        print(f"Error: {e}")
    print()
    
    # Test 2: Invalid API key
    print("Test 2: Request with invalid API key")
    try:
        headers = {"X-API-Key": invalid_api_key}
        response = requests.post(ai_endpoint, json=test_data, headers=headers, params={"tenant_id": 1})
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
        print(f"Expected: 401 Unauthorized")
    except Exception as e:
        print(f"Error: {e}")
    print()
    
    # Test 3: Valid API key
    print("Test 3: Request with valid API key")
    try:
        headers = {"X-API-Key": valid_api_key}
        response = requests.post(ai_endpoint, json=test_data, headers=headers, params={"tenant_id": 1})
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
        print(f"Expected: 200 OK or 500 if AI service not available")
    except Exception as e:
        print(f"Error: {e}")
    print()
    
    print("=== API Key Authentication Tests Complete ===")

if __name__ == "__main__":
    test_api_key_authentication()
