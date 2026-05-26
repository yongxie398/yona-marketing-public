"""
Test 1.2: API Response Caching Headers
Validates Cache-Control headers are present on optimized endpoints.
"""

import requests
import time
import sys

BASE_URL = "http://localhost:8000"

# Get a real store ID from the database
# For testing, we'll use a placeholder and check if endpoints exist

endpoints = [
    ('/api/v1/analytics/revenue/', 'max-age=300'),
    ('/api/v1/analytics/campaign-performance/', 'max-age=300'),
    ('/api/v1/ai/insights/', 'max-age=300'),
    ('/api/v1/ai/agent-performance/', 'max-age=300'),
    ('/api/v1/analytics/performance-chart/', 'max-age=300'),
]

def test_caching_headers():
    print("=" * 60)
    print("TEST 1.2: API Response Caching Headers")
    print("=" * 60)
    
    # Use a test store ID (this will 404 but we can still check headers)
    store_id = "test-store-12345"
    
    print(f"\n🧪 Testing {len(endpoints)} endpoints for Cache-Control headers...")
    print(f"   Using store ID: {store_id}")
    
    all_passed = True
    
    for endpoint_path, expected_cache in endpoints:
        url = f"{BASE_URL}{endpoint_path}{store_id}"
        
        try:
            # First request
            start = time.time()
            r1 = requests.get(url, timeout=5)
            t1 = time.time() - start
            
            # Second request (should be cached)
            start = time.time()
            r2 = requests.get(url, timeout=5)
            t2 = time.time() - start
            
            # Check Cache-Control header
            cache_control = r1.headers.get('Cache-Control', '')
            has_cache_header = 'max-age' in cache_control or 'stale-while-revalidate' in cache_control
            
            print(f"\n📍 {endpoint_path}{{store_id}}")
            print(f"   Status: {r1.status_code}")
            print(f"   Cache-Control: {cache_control}")
            print(f"   First request: {t1*1000:.2f}ms")
            print(f"   Second request: {t2*1000:.2f}ms")
            
            if has_cache_header:
                print(f"   ✅ Cache header present")
            else:
                print(f"   ❌ Cache header missing")
                all_passed = False
                
        except Exception as e:
            print(f"\n📍 {endpoint_path}{{store_id}}")
            print(f"   ❌ Error: {e}")
            all_passed = False
    
    print("\n" + "=" * 60)
    if all_passed:
        print("✅ PASS: All endpoints have Cache-Control headers")
        return True
    else:
        print("❌ FAIL: Some endpoints missing cache headers")
        return False

if __name__ == "__main__":
    result = test_caching_headers()
    sys.exit(0 if result else 1)
