#!/usr/bin/env python3
"""
Test API endpoints are working correctly.
"""

import requests
import sys

BASE_URL = "http://localhost:8000"

def test_health_check():
    """Test the health endpoint."""
    print("Testing health endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            print(f"  ✓ Health check: {response.json()}")
            return True
        else:
            print(f"  ✗ Health check failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ✗ Health check error: {e}")
        return False


def test_plans_endpoint():
    """Test the billing plans endpoint."""
    print("\nTesting billing plans endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/api/v1/billing/plans", timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"  ✓ Plans endpoint: {len(data)} plans found")
            for plan in data:
                print(f"    - {plan['name']}: ${plan['price_monthly']}/mo + {plan['revenue_share_percentage']}%")
            return True
        else:
            print(f"  ✗ Plans endpoint failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ✗ Plans endpoint error: {e}")
        return False


def test_api_docs():
    """Test the API docs are accessible."""
    print("\nTesting API docs...")
    try:
        response = requests.get(f"{BASE_URL}/docs", timeout=5)
        if response.status_code == 200:
            print(f"  ✓ API docs accessible at {BASE_URL}/docs")
            return True
        else:
            print(f"  ✗ API docs failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ✗ API docs error: {e}")
        return False


def test_cors():
    """Test CORS headers are present."""
    print("\nTesting CORS headers...")
    try:
        headers = {
            "Origin": "http://localhost:3001",
            "Access-Control-Request-Method": "GET"
        }
        response = requests.options(f"{BASE_URL}/api/v1/billing/plans", headers=headers, timeout=5)
        
        cors_headers = [
            "access-control-allow-origin",
            "access-control-allow-methods",
            "access-control-allow-headers"
        ]
        
        found = [h for h in cors_headers if h in response.headers.lower()]
        if found:
            print(f"  ✓ CORS headers present: {', '.join(found)}")
            return True
        else:
            print(f"  ⚠ CORS headers not found in preflight response")
            # Try actual request
            response = requests.get(
                f"{BASE_URL}/api/v1/billing/plans",
                headers={"Origin": "https://lulu-frockless-impededly.ngrok-free.dev"},
                timeout=5
            )
            if "access-control-allow-origin" in response.headers:
                print(f"  ✓ CORS headers present in actual response")
                return True
            return False
    except Exception as e:
        print(f"  ✗ CORS test error: {e}")
        return False


def run_api_tests():
    """Run all API tests."""
    print("=" * 60)
    print("Testing API Endpoints")
    print("=" * 60)
    print(f"Base URL: {BASE_URL}")
    print()
    
    tests = [
        ("Health Check", test_health_check),
        ("Plans Endpoint", test_plans_endpoint),
        ("API Docs", test_api_docs),
        ("CORS Headers", test_cors),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            if test_func():
                passed += 1
            else:
                failed += 1
        except Exception as e:
            print(f"  ✗ {name} error: {e}")
            failed += 1
    
    print("\n" + "=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)
    
    return failed == 0


if __name__ == "__main__":
    success = run_api_tests()
    sys.exit(0 if success else 1)
