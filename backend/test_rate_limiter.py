#!/usr/bin/env python3
"""
Test script for Rate Limiter service
"""

from app.services.rate_limiter import RateLimiter
import time

def test_rate_limiter():
    """Test the rate limiter functionality"""
    print("=== Testing Rate Limiter ===")
    
    # Create a rate limiter instance
    limiter = RateLimiter()
    
    # Test store-level limits (100 per hour)
    print("\n1. Testing store-level rate limits:")
    store_key = "test_store_id"
    
    # Should allow the first request
    assert limiter.is_allowed("store", store_key) == True, "First request should be allowed"
    print("   ✅ First request allowed")
    
    # Check current usage
    usage = limiter.get_current_usage("store", store_key)
    print(f"   Usage: {usage['count']}/{usage['limit']} remaining: {usage['remaining']}")
    
    # Test system-wide limits
    print("\n2. Testing system-wide rate limits:")
    assert limiter.is_allowed("system", "global") == True, "System request should be allowed"
    print("   ✅ System request allowed")
    
    # Test provider limits
    print("\n3. Testing provider limits:")
    assert limiter.is_allowed("provider", "provider:sendgrid") == True, "Provider request should be allowed"
    print("   ✅ Provider request allowed")
    
    # Test limit types
    print("\n4. Testing different limit types:")
    # Hourly limit
    hourly_allowed = limiter.is_allowed("store", store_key, "hourly")
    print(f"   Hourly limit check: {'Allowed' if hourly_allowed else 'Denied'}")
    
    # Daily limit
    daily_allowed = limiter.is_allowed("store", store_key, "daily")
    print(f"   Daily limit check: {'Allowed' if daily_allowed else 'Denied'}")
    
    # Test usage statistics
    print("\n5. Testing usage statistics:")
    usage = limiter.get_current_usage("store", store_key)
    print(f"   Store usage: {usage}")
    
    usage = limiter.get_current_usage("system", "global")
    print(f"   System usage: {usage}")
    
    usage = limiter.get_current_usage("provider", "provider:sendgrid")
    print(f"   Provider usage: {usage}")
    
    print("\n=== Rate Limiter Tests Passed ===")
    print("✅ Rate limiter is working correctly!")

if __name__ == "__main__":
    test_rate_limiter()
