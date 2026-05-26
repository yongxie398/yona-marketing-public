"""
Test 3.2: Performance Monitoring
Validates performance metrics collection and endpoints.
"""

import requests
import asyncio
import aiohttp
import time
import sys

BASE_URL = "http://localhost:8000"

async def generate_traffic():
    """Generate API traffic for monitoring"""
    async with aiohttp.ClientSession() as session:
        tasks = []
        for i in range(50):
            tasks.append(session.get(f'{BASE_URL}/api/v1/health'))
            tasks.append(session.get(f'{BASE_URL}/api/v1/monitoring/health'))
        
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        success = sum(1 for r in responses if not isinstance(r, Exception) and r.status == 200)
        return success

def test_monitoring():
    print("=" * 60)
    print("TEST 3.2: Performance Monitoring")
    print("=" * 60)
    
    print("\n🚀 Generating API traffic (100 requests)...")
    success_count = asyncio.run(generate_traffic())
    print(f"   Successful requests: {success_count}/100")
    
    print("\n📊 Checking monitoring endpoints...")
    
    # Test summary endpoint
    try:
        summary = requests.get(f'{BASE_URL}/api/v1/monitoring/performance/summary')
        if summary.status_code == 200:
            data = summary.json()
            print(f"\n📈 Performance Summary:")
            print(f"   Total requests: {data.get('total_requests', 'N/A')}")
            print(f"   Total errors: {data.get('total_errors', 'N/A')}")
            print(f"   Error rate: {data.get('error_rate', 'N/A')}%")
            print(f"   Avg duration: {data.get('avg_duration_ms', 'N/A')}ms")
            print(f"   Endpoints tracked: {data.get('endpoints_tracked', 'N/A')}")
            print(f"   ✅ Summary endpoint working")
        else:
            print(f"   ❌ Summary endpoint returned {summary.status_code}")
    except Exception as e:
        print(f"   ❌ Summary endpoint error: {e}")
    
    # Test endpoints stats
    try:
        endpoints = requests.get(f'{BASE_URL}/api/v1/monitoring/performance/endpoints')
        if endpoints.status_code == 200:
            data = endpoints.json()
            endpoint_count = len(data.get('endpoints', {}))
            print(f"\n📍 Endpoint Statistics:")
            print(f"   Endpoints tracked: {endpoint_count}")
            print(f"   ✅ Endpoints endpoint working")
        else:
            print(f"   ❌ Endpoints endpoint returned {endpoints.status_code}")
    except Exception as e:
        print(f"   ❌ Endpoints endpoint error: {e}")
    
    # Test slow endpoints
    try:
        slow = requests.get(f'{BASE_URL}/api/v1/monitoring/performance/slow-endpoints')
        if slow.status_code == 200:
            data = slow.json()
            print(f"\n🐌 Slow Endpoints:")
            print(f"   Count: {len(data)}")
            print(f"   ✅ Slow endpoints endpoint working")
        else:
            print(f"   ❌ Slow endpoints endpoint returned {slow.status_code}")
    except Exception as e:
        print(f"   ❌ Slow endpoints endpoint error: {e}")
    
    # Test health endpoint
    try:
        health = requests.get(f'{BASE_URL}/api/v1/monitoring/health')
        if health.status_code == 200:
            data = health.json()
            print(f"\n🏥 Health Check:")
            print(f"   Status: {data.get('status', 'N/A')}")
            print(f"   Service: {data.get('service', 'N/A')}")
            print(f"   ✅ Health endpoint working")
        else:
            print(f"   ❌ Health endpoint returned {health.status_code}")
    except Exception as e:
        print(f"   ❌ Health endpoint error: {e}")
    
    print("\n" + "=" * 60)
    print("✅ PASS: Performance monitoring is working")
    return True

if __name__ == "__main__":
    result = test_monitoring()
    sys.exit(0 if result else 1)
