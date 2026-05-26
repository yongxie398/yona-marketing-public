#!/usr/bin/env python3
"""Run billing performance tests"""

import subprocess
import sys
import psycopg2
import requests
import time
import statistics

DB_CONFIG = {
    'host': 'localhost',
    'database': 'intelligent_sales_marketing',
    'user': 'postgres',
    'password': 'postgres'
}

BASE_URL = "http://localhost:8000/api/v1/billing"

def get_store_id():
    """Get a valid store_id from database"""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute("SELECT id FROM stores LIMIT 1")
        result = cur.fetchone()
        conn.close()
        return result[0] if result else None
    except Exception as e:
        print(f"Database error: {e}")
        return None

def wait_for_server(timeout=30):
    """Wait for backend server to be ready"""
    print("Waiting for server...")
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get("http://localhost:8000/api/v1/system/health", timeout=2)
            if r.status_code == 200:
                print("✅ Server is ready")
                return True
        except:
            pass
        time.sleep(1)
    print("❌ Server timeout")
    return False

def test_endpoint(name, url, iterations=5):
    """Test endpoint performance"""
    times = []
    errors = 0
    
    print(f"\n{'-'*60}")
    print(f"Testing: {name}")
    print(f"URL: {url}")
    print(f"{'-'*60}")
    
    for i in range(iterations):
        try:
            start = time.time()
            r = requests.get(url, timeout=10)
            elapsed = time.time() - start
            times.append(elapsed)
            
            status = "✅" if r.status_code == 200 else "❌"
            print(f"  Run {i+1}: {elapsed:.3f}s {status}")
            
            if r.status_code != 200:
                errors += 1
                print(f"    Error: HTTP {r.status_code}")
        except Exception as e:
            errors += 1
            print(f"  Run {i+1}: ERROR - {e}")
    
    if times:
        print(f"\n  Results:")
        print(f"    Average: {statistics.mean(times):.3f}s")
        print(f"    Min: {min(times):.3f}s")
        print(f"    Max: {max(times):.3f}s")
        print(f"    Median: {statistics.median(times):.3f}s")
    
    return times, errors

def main():
    print("="*60)
    print("BILLING PERFORMANCE TEST")
    print("="*60)
    
    # Wait for server
    if not wait_for_server():
        sys.exit(1)
    
    # Get store_id
    store_id = get_store_id()
    if not store_id:
        print("❌ No store_id found in database")
        sys.exit(1)
    
    print(f"\nUsing store_id: {store_id}")
    
    # Run tests
    results = {}
    
    # Test 1: Dashboard
    times, errors = test_endpoint("Dashboard", f"{BASE_URL}/stores/{store_id}/dashboard")
    results["dashboard"] = (times, errors)
    
    # Test 2: Unified Dashboard
    times, errors = test_endpoint("Unified Dashboard", f"{BASE_URL}/stores/{store_id}/dashboard-unified")
    results["unified"] = (times, errors)
    
    # Test 3: Activity Feed
    times, errors = test_endpoint("Activity Feed", f"{BASE_URL}/stores/{store_id}/activity-feed?limit=50")
    results["activity"] = (times, errors)
    
    # Test 4: Invoices
    times, errors = test_endpoint("Invoices", f"{BASE_URL}/stores/{store_id}/invoices?limit=20")
    results["invoices"] = (times, errors)
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    for name, (times, errors) in results.items():
        if times:
            avg = statistics.mean(times)
            status = "✅ PASS" if avg < 1.0 and errors == 0 else "⚠️ WARN" if avg < 2.0 else "❌ FAIL"
            print(f"{status} {name:20s}: avg={avg:.3f}s, errors={errors}")
        else:
            print(f"❌ {name:20s}: No successful requests")
    
    print("="*60)

if __name__ == "__main__":
    main()
