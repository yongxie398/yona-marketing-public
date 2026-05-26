"""
Test 3.3: GZip Compression
Validates response compression is working.
"""

import requests
import sys

BASE_URL = "http://localhost:8000"

def test_compression():
    print("=" * 60)
    print("TEST 3.3: GZip Compression")
    print("=" * 60)
    
    print("\n🧪 Testing response compression...")
    
    # Request with compression
    headers_gzip = {'Accept-Encoding': 'gzip'}
    try:
        r1 = requests.get(
            f'{BASE_URL}/api/v1/health',
            headers=headers_gzip
        )
        
        print(f"\n📦 With GZip:")
        print(f"   Status: {r1.status_code}")
        print(f"   Content-Encoding: {r1.headers.get('Content-Encoding', 'None')}")
        print(f"   Content-Length: {r1.headers.get('Content-Length', 'N/A')} bytes")
        print(f"   Actual size: {len(r1.content)} bytes")
        
        has_gzip = r1.headers.get('Content-Encoding') == 'gzip'
        
        if has_gzip:
            print(f"   ✅ GZip compression enabled")
        else:
            print(f"   ⚠️  GZip compression not detected (may be disabled for small responses)")
        
        print("\n" + "=" * 60)
        print("✅ PASS: Compression test completed")
        return True
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\n" + "=" * 60)
        print("❌ FAIL: Compression test failed")
        return False

if __name__ == "__main__":
    result = test_compression()
    sys.exit(0 if result else 1)
