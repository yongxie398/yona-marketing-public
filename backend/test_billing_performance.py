"""Billing Performance Test Script

Tests the billing optimization endpoints using real database data.
Run this after starting the backend server.
"""

import requests
import time
import statistics
import json
from datetime import datetime

BASE_URL = "http://localhost:8000/api/v1/billing"

# Get store_id from environment or use a default for testing
# In production, this should be a valid store_id from your database
TEST_STORE_ID = None

def get_test_store():
    """Get a valid store_id from the database via API."""
    global TEST_STORE_ID
    
    # Try to get stores from the admin endpoint or database
    # For now, we'll use a placeholder that should be replaced
    print("=" * 60)
    print("BILLING PERFORMANCE TEST")
    print("=" * 60)
    print("\nPlease enter a valid store_id from your database:")
    print("(You can get one by running: SELECT id FROM stores LIMIT 1;)")
    
    # For automated testing, you can set TEST_STORE_ID here
    # TEST_STORE_ID = "your-store-uuid-here"
    
    return TEST_STORE_ID

def test_endpoint(endpoint_name, url, iterations=10):
    """Test an endpoint and collect timing statistics."""
    times = []
    errors = 0
    
    print(f"\n{'-' * 60}")
    print(f"Testing: {endpoint_name}")
    print(f"URL: {url}")
    print(f"Iterations: {iterations}")
    print(f"{'-' * 60}")
    
    for i in range(iterations):
        try:
            start = time.time()
            response = requests.get(url, timeout=30)
            elapsed = time.time() - start
            times.append(elapsed)
            
            status = "✅" if response.status_code == 200 else "❌"
            print(f"  Run {i+1:2d}: {elapsed:.3f}s {status}")
            
            if response.status_code != 200:
                errors += 1
                print(f"    Error: HTTP {response.status_code}")
                
        except Exception as e:
            errors += 1
            print(f"  Run {i+1:2d}: ERROR - {str(e)}")
    
    if times:
        print(f"\n  Results:")
        print(f"    Average: {statistics.mean(times):.3f}s")
        print(f"    Min:     {min(times):.3f}s")
        print(f"    Max:     {max(times):.3f}s")
        print(f"    Median:  {statistics.median(times):.3f}s")
        if len(times) > 1:
            print(f"    Stdev:   {statistics.stdev(times):.3f}s")
    
    if errors > 0:
        print(f"    Errors:  {errors}/{iterations}")
    
    return times, errors

def test_dashboard(store_id):
    """Test the dashboard endpoint."""
    url = f"{BASE_URL}/stores/{store_id}/dashboard"
    times, errors = test_endpoint("Dashboard Endpoint", url, iterations=10)
    
    # Verify response structure
    try:
        response = requests.get(url)
        data = response.json()
        print(f"\n  Response Structure Check:")
        print(f"    ✅ plan" if "plan" in data else "    ❌ plan missing")
        print(f"    ✅ billing_period" if "billing_period" in data else "    ❌ billing_period missing")
        print(f"    ✅ metrics" if "metrics" in data else "    ❌ metrics missing")
    except Exception as e:
        print(f"    ❌ Failed to parse response: {e}")
    
    return times, errors

def test_unified_dashboard(store_id):
    """Test the unified dashboard endpoint."""
    url = f"{BASE_URL}/stores/{store_id}/dashboard-unified"
    times, errors = test_endpoint("Unified Dashboard", url, iterations=10)
    
    # Verify response structure
    try:
        response = requests.get(url)
        data = response.json()
        print(f"\n  Response Structure Check:")
        fields = ["plan", "subscription", "metrics", "activities", "invoice_summary", "first_month_free"]
        for field in fields:
            print(f"    ✅ {field}" if field in data else f"    ❌ {field} missing")
        
        if "activities" in data:
            print(f"    Activities count: {len(data['activities'])}")
    except Exception as e:
        print(f"    ❌ Failed to parse response: {e}")
    
    return times, errors

def test_activity_feed(store_id):
    """Test the activity feed endpoint."""
    url = f"{BASE_URL}/stores/{store_id}/activity-feed?limit=50"
    times, errors = test_endpoint("Activity Feed", url, iterations=10)
    
    # Test with different limits
    for limit in [10, 50]:
        url = f"{BASE_URL}/stores/{store_id}/activity-feed?limit={limit}"
        times, _ = test_endpoint(f"Activity Feed (limit={limit})", url, iterations=5)
    
    return times, errors

def test_invoices(store_id):
    """Test the invoices endpoint with pagination."""
    url = f"{BASE_URL}/stores/{store_id}/invoices?limit=20"
    times, errors = test_endpoint("Invoices List", url, iterations=10)
    
    # Test pagination
    try:
        response = requests.get(url)
        data = response.json()
        
        if "pagination" in data:
            pagination = data["pagination"]
            print(f"\n  Pagination Check:")
            print(f"    has_more: {pagination.get('has_more', 'N/A')}")
            print(f"    limit: {pagination.get('limit', 'N/A')}")
            
            if pagination.get("has_more") and pagination.get("next_cursor"):
                # Test cursor pagination
                cursor_url = f"{url}&cursor={pagination['next_cursor']}"
                cursor_times, _ = test_endpoint("Invoices (cursor pagination)", cursor_url, iterations=3)
    except Exception as e:
        print(f"    ❌ Failed to test pagination: {e}")
    
    return times, errors

def test_cache_effectiveness(store_id):
    """Test if caching is working."""
    print(f"\n{'-' * 60}")
    print("Testing Cache Effectiveness")
    print(f"{'-' * 60}")
    
    url = f"{BASE_URL}/stores/{store_id}/dashboard"
    
    # First call (cold cache)
    start = time.time()
    response1 = requests.get(url)
    time1 = time.time() - start
    
    # Second call (should be cached)
    start = time.time()
    response2 = requests.get(url)
    time2 = time.time() - start
    
    print(f"  First call (cold):  {time1:.3f}s")
    print(f"  Second call (warm): {time2:.3f}s")
    
    if time2 < time1:
        improvement = ((time1 - time2) / time1) * 100
        print(f"  ✅ Cache working! {improvement:.1f}% faster")
    else:
        print(f"  ⚠️  No significant cache improvement")
    
    # Verify data consistency
    if response1.json() == response2.json():
        print(f"  ✅ Data consistency verified")
    else:
        print(f"  ❌ Data inconsistency detected!")

def run_all_tests(store_id):
    """Run all performance tests."""
    print("\n" + "=" * 60)
    print(f"Starting tests with store_id: {store_id}")
    print("=" * 60)
    
    results = {}
    
    # Test 1: Dashboard
    times, errors = test_dashboard(store_id)
    results["dashboard"] = {"times": times, "errors": errors}
    
    # Test 2: Unified Dashboard
    times, errors = test_unified_dashboard(store_id)
    results["unified_dashboard"] = {"times": times, "errors": errors}
    
    # Test 3: Activity Feed
    times, errors = test_activity_feed(store_id)
    results["activity_feed"] = {"times": times, "errors": errors}
    
    # Test 4: Invoices
    times, errors = test_invoices(store_id)
    results["invoices"] = {"times": times, "errors": errors}
    
    # Test 5: Cache Effectiveness
    test_cache_effectiveness(store_id)
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    for name, data in results.items():
        times = data["times"]
        errors = data["errors"]
        if times:
            avg_time = statistics.mean(times)
            status = "✅ PASS" if avg_time < 1.0 and errors == 0 else "⚠️  WARN" if avg_time < 2.0 else "❌ FAIL"
            print(f"{status} {name}: avg={avg_time:.3f}s, errors={errors}")
        else:
            print(f"❌ {name}: No successful requests")
    
    print("=" * 60)

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        store_id = sys.argv[1]
    else:
        print("Usage: python test_billing_performance.py <store_id>")
        print("\nExample:")
        print("  python test_billing_performance.py 550e8400-e29b-41d4-a716-446655440000")
        
        # Try to get store_id from user input
        store_id = input("\nEnter store_id (or press Ctrl+C to exit): ").strip()
        if not store_id:
            print("No store_id provided. Exiting.")
            sys.exit(1)
    
    try:
        run_all_tests(store_id)
    except KeyboardInterrupt:
        print("\n\nTests interrupted by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n\nError running tests: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
