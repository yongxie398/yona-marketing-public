#!/usr/bin/env python3
"""
Test script for Core AI Service endpoints
"""

import requests
import json

BASE_URL = "http://localhost:8001/api/v1"

# Test cases for each required endpoint
test_cases = [
    {
        "name": "POST /events",
        "url": f"{BASE_URL}/events",
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "data": {
            "event_type": "test",
            "customer_id": "00000000-0000-0000-0000-000000000001",
            "store_id": "00000000-0000-0000-0000-000000000001",
            "occurred_at": "2026-01-14T09:00:00Z",
            "properties": {"test": "value"}
        }
    },
    {
        "name": "POST /shops/register",
        "url": f"{BASE_URL}/shops/register",
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "data": {
            "name": "Test Shop",
            "tenant_id": "00000000-0000-0000-0000-000000000001",
            "platform_store_id": "test_store_123",
            "shopify_domain": "test.myshopify.com",
            "shopify_api_key": "test_api_key",
            "shopify_access_token": "test_access_token"
        }
    },
    {
        "name": "GET /analytics/revenue/{storeId}",
        "url": f"{BASE_URL}/analytics/revenue/test-store-id",
        "method": "GET",
        "headers": {}
    },
    {
        "name": "POST /messages/send",
        "url": f"{BASE_URL}/messages/send",
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "data": {
            "recipient_id": "00000000-0000-0000-0000-000000000001",
            "content_template_id": "00000000-0000-0000-0000-000000000001",
            "channel": "email",
            "status": "sent",
            "store_id": "00000000-0000-0000-0000-000000000001"
        }
    }
]

def test_endpoint(test_case):
    """Test a single endpoint"""
    print(f"\n=== Testing {test_case['name']} ===")
    print(f"URL: {test_case['url']}")
    print(f"Method: {test_case['method']}")
    
    try:
        if test_case['method'] == "GET":
            response = requests.get(
                test_case['url'],
                headers=test_case['headers']
            )
        elif test_case['method'] == "POST":
            response = requests.post(
                test_case['url'],
                headers=test_case['headers'],
                json=test_case['data']
            )
        
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.text}")
        
        if response.status_code == 200:
            print("✅ PASSED")
            return True
        else:
            print("❌ FAILED")
            return False
            
    except Exception as e:
        print(f"❌ ERROR: {str(e)}")
        return False

def main():
    """Test all endpoints"""
    print("Testing Core AI Service Endpoints")
    print(f"Base URL: {BASE_URL}")
    print("=" * 50)
    
    results = []
    for test_case in test_cases:
        result = test_endpoint(test_case)
        results.append(result)
    
    print("\n" + "=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print(f"Total endpoints: {len(results)}")
    print(f"Passed: {sum(results)}")
    print(f"Failed: {len(results) - sum(results)}")
    
    if all(results):
        print("\n🎉 All endpoints passed!")
    else:
        print("\n⚠️  Some endpoints failed!")

if __name__ == "__main__":
    main()
