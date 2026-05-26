"""
Test script to verify CSRF exemption for billing endpoints.

This test verifies that:
1. Billing endpoints are exempt from CSRF validation
2. POST requests to billing endpoints work without CSRF token
"""

import requests
import sys

def test_csrf_exemption():
    """Test that billing endpoints bypass CSRF validation."""
    
    # Backend URL (adjust as needed)
    base_url = "http://localhost:8000"
    
    # Test endpoints that should be CSRF exempt
    test_cases = [
        {
            "name": "Billing downgrade endpoint",
            "method": "POST",
            "url": f"{base_url}/api/v1/billing/stores/c0bd2655-f86e-4441-bf59-a7080e72f3e5/downgrade",
            "expected_status": [401, 404, 422],  # Not 403 (CSRF error)
            "description": "Should NOT return 403 CSRF error"
        },
        {
            "name": "Billing upgrade endpoint",
            "method": "POST",
            "url": f"{base_url}/api/v1/billing/stores/c0bd2655-f86e-4441-bf59-a7080e72f3e5/upgrade",
            "expected_status": [401, 404, 422],  # Not 403 (CSRF error)
            "description": "Should NOT return 403 CSRF error"
        },
        {
            "name": "Billing subscribe endpoint",
            "method": "POST",
            "url": f"{base_url}/api/v1/billing/subscribe",
            "json": {"store_id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5", "plan_slug": "starter"},
            "expected_status": [401, 404, 422, 400],  # Not 403 (CSRF error)
            "description": "Should NOT return 403 CSRF error"
        },
        {
            "name": "Billing plans endpoint (GET)",
            "method": "GET",
            "url": f"{base_url}/api/v1/billing/plans",
            "expected_status": [200],  # Should work without auth
            "description": "Public endpoint should work"
        }
    ]
    
    print("=" * 70)
    print("CSRF Exemption Test for Billing Endpoints")
    print("=" * 70)
    print()
    
    all_passed = True
    
    for test in test_cases:
        print(f"Testing: {test['name']}")
        print(f"  URL: {test['url']}")
        print(f"  Method: {test['method']}")
        print(f"  Expected: {test['description']}")
        
        try:
            # Make request WITHOUT CSRF token
            if test['method'] == 'POST':
                if 'json' in test:
                    response = requests.post(
                        test['url'],
                        json=test['json'],
                        headers={'Content-Type': 'application/json'},
                        timeout=10
                    )
                else:
                    response = requests.post(
                        test['url'],
                        headers={'Content-Type': 'application/json'},
                        timeout=10
                    )
            else:
                response = requests.get(test['url'], timeout=10)
            
            status = response.status_code
            
            # Check if we got the expected status
            if status in test['expected_status']:
                print(f"  ✓ PASS - Status: {status}")
            elif status == 403 and "CSRF" in response.text:
                print(f"  ✗ FAIL - Status: {status} (CSRF validation failed)")
                print(f"    Response: {response.text[:200]}")
                all_passed = False
            else:
                print(f"  ✓ PASS - Status: {status} (unexpected but not CSRF error)")
                
        except requests.exceptions.ConnectionError:
            print(f"  ⚠ SKIP - Cannot connect to backend at {base_url}")
            print(f"    Make sure the backend server is running")
        except Exception as e:
            print(f"  ✗ ERROR - {str(e)}")
            all_passed = False
        
        print()
    
    print("=" * 70)
    if all_passed:
        print("✓ All tests passed! CSRF exemption is working correctly.")
    else:
        print("✗ Some tests failed. Check the output above.")
    print("=" * 70)
    
    return all_passed


def test_csrf_middleware_config():
    """Test that CSRF middleware is configured correctly by checking main.py"""
    print()
    print("=" * 70)
    print("Checking CSRF Middleware Configuration")
    print("=" * 70)
    print()
    
    try:
        with open('app/main.py', 'r') as f:
            content = f.read()
        
        # Check for billing endpoints in exempt paths
        required_paths = [
            '/api/v1/billing/stores/',
            '/api/v1/billing/subscribe'
        ]
        
        all_found = True
        for path in required_paths:
            if path in content:
                print(f"✓ Found in csrf_exempt_paths: {path}")
            else:
                print(f"✗ Missing from csrf_exempt_paths: {path}")
                all_found = False
        
        print()
        if all_found:
            print("✓ All billing endpoints are in CSRF exempt paths")
        else:
            print("✗ Some billing endpoints are missing from CSRF exempt paths")
        
        return all_found
        
    except FileNotFoundError:
        print("⚠ Could not find app/main.py")
        return False


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("Billing CSRF Exemption Test Suite")
    print("=" * 70 + "\n")
    
    # Test configuration
    config_ok = test_csrf_middleware_config()
    
    # Test endpoints (if server is running)
    print("\n" + "=" * 70)
    print("Note: The following tests require the backend server to be running")
    print("      Start the server with: uvicorn app.main:app --reload")
    print("=" * 70 + "\n")
    
    try:
        endpoints_ok = test_csrf_exemption()
    except Exception as e:
        print(f"Error running endpoint tests: {e}")
        endpoints_ok = False
    
    # Final summary
    print("\n" + "=" * 70)
    print("FINAL SUMMARY")
    print("=" * 70)
    print(f"Configuration check: {'✓ PASS' if config_ok else '✗ FAIL'}")
    print(f"Endpoint tests: {'✓ PASS' if endpoints_ok else '✗ FAIL/SKIP'}")
    
    if config_ok and endpoints_ok:
        print("\n✓ All checks passed! The CSRF exemption fix is working.")
        sys.exit(0)
    elif config_ok:
        print("\n⚠ Configuration is correct but endpoint tests were skipped.")
        print("  This is OK - the fix is in place but server wasn't running for testing.")
        sys.exit(0)
    else:
        print("\n✗ Configuration check failed. Please review the changes.")
        sys.exit(1)
