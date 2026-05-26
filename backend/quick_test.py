#!/usr/bin/env python3
"""Quick billing performance test"""

import requests
import time
import statistics
import psycopg2

print("="*60)
print("BILLING PERFORMANCE TEST")
print("="*60)

# Database config
DB_CONFIG = {
    'host': 'localhost',
    'database': 'intelligent_sales_marketing',
    'user': 'postgres',
    'password': 'postgres'
}

BASE_URL = "http://127.0.0.1:8000/api/v1/billing"

# Check server health
print("\n1. Checking server health...")
try:
    r = requests.get("http://127.0.0.1:8000/api/v1/system/health", timeout=5)
    print(f"   Server status: {r.status_code}")
    if r.status_code != 200:
        print("   ❌ Server not ready")
        exit(1)
    print("   ✅ Server is ready")
except Exception as e:
    print(f"   ❌ Server error: {e}")
    exit(1)

# Get store_id
print("\n2. Getting store_id from database...")
try:
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute("SELECT id FROM stores LIMIT 1")
    result = cur.fetchone()
    conn.close()
    
    if not result:
        print("   ❌ No stores found in database")
        exit(1)
    
    store_id = result[0]
    print(f"   ✅ Using store_id: {store_id}")
except Exception as e:
    print(f"   ❌ Database error: {e}")
    exit(1)

# Test endpoints
endpoints = [
    ("Dashboard", f"{BASE_URL}/stores/{store_id}/dashboard", 5),
    ("Unified Dashboard", f"{BASE_URL}/stores/{store_id}/dashboard-unified", 5),
    ("Activity Feed", f"{BASE_URL}/stores/{store_id}/activity-feed?limit=50", 5),
    ("Invoices", f"{BASE_URL}/stores/{store_id}/invoices?limit=20", 5),
]

results = {}

for name, url, iterations in endpoints:
    print(f"\n3. Testing: {name}")
    print(f"   URL: {url}")
    
    times = []
    errors = 0
    
    for i in range(iterations):
        try:
            start = time.time()
            r = requests.get(url, timeout=10)
            elapsed = time.time() - start
            times.append(elapsed)
            
            status = "✅" if r.status_code == 200 else "❌"
            print(f"      Run {i+1}: {elapsed:.3f}s {status}")
            
            if r.status_code != 200:
                errors += 1
                print(f"         Error: HTTP {r.status_code}")
        except Exception as e:
            errors += 1
            print(f"      Run {i+1}: ERROR - {str(e)[:50]}")
    
    if times:
        avg = statistics.mean(times)
        results[name] = {"avg": avg, "min": min(times), "max": max(times), "errors": errors}
        print(f"   📊 Average: {avg:.3f}s | Min: {min(times):.3f}s | Max: {max(times):.3f}s")
    else:
        results[name] = {"avg": 0, "min": 0, "max": 0, "errors": errors}

# Summary
print("\n" + "="*60)
print("TEST SUMMARY")
print("="*60)

for name, data in results.items():
    avg = data["avg"]
    errors = data["errors"]
    
    if avg == 0:
        status = "❌ FAIL"
    elif avg < 0.5 and errors == 0:
        status = "✅ EXCELLENT"
    elif avg < 1.0 and errors == 0:
        status = "✅ PASS"
    elif avg < 2.0:
        status = "⚠️  WARN"
    else:
        status = "❌ FAIL"
    
    print(f"{status} {name:20s}: avg={avg:.3f}s, errors={errors}")

print("="*60)
print("\nTarget Times:")
print("  Dashboard:        <500ms")
print("  Unified Dashboard: <500ms")
print("  Activity Feed:    <200ms")
print("  Invoices:         <100ms")
print("="*60)
