"""
Test 1.1: Database Connection Pool Scaling
Validates connection pool configuration and concurrent request handling.
"""

import asyncio
import aiohttp
import time
import sys
from datetime import datetime

# Add app to path
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.db import engine

BASE_URL = "http://localhost:8000"

async def test_connection_pool():
    """Test database connection pool scaling"""
    print("=" * 60)
    print("TEST 1.1: Database Connection Pool Scaling")
    print("=" * 60)
    
    # Check pool configuration
    pool = engine.pool
    print(f"\n📊 Pool Configuration:")
    print(f"   Pool size: {pool.size()}")
    print(f"   Max overflow: {pool._max_overflow}")
    print(f"   Pool class: {pool.__class__.__name__}")
    
    # Test concurrent requests
    print(f"\n🚀 Testing 50 concurrent API requests...")
    
    async with aiohttp.ClientSession() as session:
        tasks = []
        for i in range(50):
            task = session.get(f'{BASE_URL}/api/v1/health')
            tasks.append(task)
        
        start = time.time()
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        duration = time.time() - start
        
        success_count = sum(1 for r in responses if not isinstance(r, Exception) and r.status == 200)
        error_count = len(responses) - success_count
        
        print(f"\n📈 Results:")
        print(f"   Successful requests: {success_count}/50")
        print(f"   Failed requests: {error_count}")
        print(f"   Total duration: {duration:.2f}s")
        print(f"   Average response time: {duration/50*1000:.2f}ms")
        print(f"   Requests per second: {50/duration:.1f}")
        
        # Check pool utilization after test
        print(f"\n📊 Pool Status After Test:")
        print(f"   Checked in connections: {pool.checkedin()}")
        print(f"   Checked out connections: {pool.checkedout()}")
        
        # Verify results
        if success_count == 50:
            print("\n✅ PASS: All 50 requests completed successfully")
            return True
        else:
            print(f"\n❌ FAIL: Only {success_count}/50 requests succeeded")
            return False

if __name__ == "__main__":
    result = asyncio.run(test_connection_pool())
    sys.exit(0 if result else 1)
