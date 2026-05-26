#!/usr/bin/env python3
"""
Unsubscribe API Endpoints Live Test
Tests the public unsubscribe API endpoints using local development database.
No mocks - uses real database and API server.
"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(__file__))

import requests
import json

# Disable proxies for local testing
session = requests.Session()
session.trust_env = False  # Don't read proxy settings from environment

from datetime import datetime
from uuid import UUID
from sqlalchemy import text
from app.db import engine
from app.services.unsubscribe_token_service import UnsubscribeTokenService

# Configuration
BASE_URL = "http://localhost:8001"
API_PREFIX = "/api/v1"

# Test results
results = []

# Test customer data (populated in setup)
test_customer_id = None
test_store_id = None
test_email = None
test_token = None


def setup_test_data():
    """Query database for a valid customer to use in tests."""
    global test_customer_id, test_store_id, test_email, test_token
    
    print("\n🔧 Setting up test data...")
    print("-" * 60)
    
    with engine.connect() as conn:
        # Get a customer with email preferences
        result = conn.execute(text("""
            SELECT c.id, c.store_id, c.email, ep.id as pref_id
            FROM customers c
            LEFT JOIN email_preferences ep ON c.id = ep.customer_id
            WHERE c.email IS NOT NULL
            LIMIT 1
        """))
        row = result.fetchone()
        
        if not row:
            print("❌ No valid customer found in database")
            return False
        
        test_customer_id = str(row[0])
        test_store_id = str(row[1])
        test_email = row[2]
        
        # Generate token
        test_token = UnsubscribeTokenService.generate_token(
            UUID(test_customer_id), 
            test_email
        )
        
        print(f"✅ Test customer: {test_email}")
        print(f"✅ Customer ID: {test_customer_id}")
        print(f"✅ Store ID: {test_store_id}")
        print(f"✅ Token generated: {test_token[:50]}...")
        
        return True


def verify_database_state(customer_id, store_id, expected_prefs):
    """Verify preferences in database match expected values."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT cart_abandonment, browse_abandonment, post_purchase, 
                   repeat_purchase, marketing, all_marketing, unsubscribed_at
            FROM email_preferences
            WHERE customer_id = :customer_id AND store_id = :store_id
        """), {"customer_id": customer_id, "store_id": store_id})
        
        row = result.fetchone()
        if not row:
            return False, "No preferences found in database"
        
        db_prefs = {
            "cart_abandonment": row[0],
            "browse_abandonment": row[1],
            "post_purchase": row[2],
            "repeat_purchase": row[3],
            "marketing": row[4],
            "all_marketing": row[5],
            "unsubscribed_at": row[6]
        }
        
        for key, expected_value in expected_prefs.items():
            if key not in db_prefs:
                return False, f"Missing key in database: {key}"
            if db_prefs[key] != expected_value:
                return False, f"{key}: expected {expected_value}, got {db_prefs[key]}"
        
        return True, db_prefs


def test_get_preferences():
    """Test GET /unsubscribe/customer/{customer_id}/preferences"""
    print("\n🧪 Test 1: GET /unsubscribe/customer/{customer_id}/preferences")
    print("-" * 60)
    
    url = f"{BASE_URL}{API_PREFIX}/unsubscribe/customer/{test_customer_id}/preferences"
    params = {"token": test_token}
    
    try:
        response = session.get(url, params=params, timeout=10)
        
        if response.status_code != 200:
            print(f"❌ Expected 200, got {response.status_code}")
            print(f"   Response: {response.text}")
            return False
        
        data = response.json()
        
        if "email" not in data:
            print("❌ Missing 'email' in response")
            return False
        
        if "preferences" not in data:
            print("❌ Missing 'preferences' in response")
            return False
        
        prefs = data["preferences"]
        required_keys = [
            "cart_abandonment", "browse_abandonment", "post_purchase",
            "repeat_purchase", "marketing", "all_marketing"
        ]
        
        for key in required_keys:
            if key not in prefs:
                print(f"❌ Missing '{key}' in preferences")
                return False
        
        print(f"✅ Status: 200 OK")
        print(f"✅ Email: {data['email']}")
        print(f"✅ All preference keys present")
        print(f"   Current preferences: {json.dumps(prefs, indent=2)}")
        
        return True
        
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


def test_update_single_preference():
    """Test POST /unsubscribe/customer - update single preference"""
    print("\n🧪 Test 2: POST /unsubscribe/customer - Update single preference")
    print("-" * 60)
    
    url = f"{BASE_URL}{API_PREFIX}/unsubscribe/customer"
    
    # First, set all to true
    payload = {
        "customer_id": test_customer_id,
        "token": test_token,
        "preferences": {
            "cart_abandonment": True,
            "browse_abandonment": True,
            "post_purchase": True,
            "repeat_purchase": True,
            "marketing": True,
            "all_marketing": True
        }
    }
    
    try:
        response = session.post(url, json=payload, timeout=10)
        
        # Now update only marketing to false
        payload["preferences"] = {
            "marketing": False
        }
        
        response = session.post(url, json=payload, timeout=10)
        
        if response.status_code != 200:
            print(f"❌ Expected 200, got {response.status_code}")
            print(f"   Response: {response.text}")
            return False
        
        data = response.json()
        
        if data.get("status") != "success":
            print(f"❌ Expected status 'success', got '{data.get('status')}'")
            return False
        
        # Verify database state
        success, msg = verify_database_state(
            test_customer_id, 
            test_store_id,
            {"marketing": False}
        )
        
        if not success:
            print(f"❌ Database verification failed: {msg}")
            return False
        
        print(f"✅ Status: 200 OK")
        print(f"✅ Response: {data.get('message')}")
        print(f"✅ Database updated: marketing = False")
        
        return True
        
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


def test_update_multiple_preferences():
    """Test POST /unsubscribe/customer - update multiple preferences"""
    print("\n🧪 Test 3: POST /unsubscribe/customer - Update multiple preferences")
    print("-" * 60)
    
    url = f"{BASE_URL}{API_PREFIX}/unsubscribe/customer"
    
    payload = {
        "customer_id": test_customer_id,
        "token": test_token,
        "preferences": {
            "cart_abandonment": False,
            "browse_abandonment": False,
            "all_marketing": False
        }
    }
    
    try:
        response = session.post(url, json=payload, timeout=10)
        
        if response.status_code != 200:
            print(f"❌ Expected 200, got {response.status_code}")
            print(f"   Response: {response.text}")
            return False
        
        data = response.json()
        
        # Verify database state
        success, msg = verify_database_state(
            test_customer_id,
            test_store_id,
            {
                "cart_abandonment": False,
                "browse_abandonment": False,
                "marketing": False  # Should still be false from previous test
            }
        )
        
        if not success:
            print(f"❌ Database verification failed: {msg}")
            return False
        
        print(f"✅ Status: 200 OK")
        print(f"✅ Response: {data.get('message')}")
        print(f"✅ Database updated: cart_abandonment=False, browse_abandonment=False")
        
        return True
        
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


def test_unsubscribe_all():
    """Test POST /unsubscribe/customer - unsubscribe from all"""
    print("\n🧪 Test 4: POST /unsubscribe/customer - Unsubscribe from all")
    print("-" * 60)
    
    url = f"{BASE_URL}{API_PREFIX}/unsubscribe/customer"
    
    payload = {
        "customer_id": test_customer_id,
        "token": test_token,
        "reason": "too_many_emails"
    }
    
    try:
        response = session.post(url, json=payload, timeout=10)
        
        if response.status_code != 200:
            print(f"❌ Expected 200, got {response.status_code}")
            print(f"   Response: {response.text}")
            return False
        
        data = response.json()
        
        # Verify database state - all should be false
        success, msg = verify_database_state(
            test_customer_id,
            test_store_id,
            {
                "cart_abandonment": False,
                "browse_abandonment": False,
                "post_purchase": False,
                "repeat_purchase": False,
                "marketing": False,
                "all_marketing": False
            }
        )
        
        if not success:
            print(f"❌ Database verification failed: {msg}")
            return False
        
        # Check for unsubscribe log entry
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT COUNT(*) FROM unsubscribe_logs 
                WHERE customer_id = :customer_id AND action = 'unsubscribe'
            """), {"customer_id": test_customer_id})
            log_count = result.fetchone()[0]
        
        print(f"✅ Status: 200 OK")
        print(f"✅ Response: {data.get('message')}")
        print(f"✅ All preferences set to False")
        print(f"✅ Unsubscribe log entries: {log_count}")
        
        return True
        
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


def test_resubscribe():
    """Test POST /resubscribe/customer"""
    print("\n🧪 Test 5: POST /resubscribe/customer")
    print("-" * 60)
    
    url = f"{BASE_URL}{API_PREFIX}/resubscribe/customer"
    
    payload = {
        "customer_id": test_customer_id,
        "token": test_token
    }
    
    try:
        response = session.post(url, json=payload, timeout=10)
        
        if response.status_code != 200:
            print(f"❌ Expected 200, got {response.status_code}")
            print(f"   Response: {response.text}")
            return False
        
        data = response.json()
        
        # Verify database state - all should be true
        success, msg = verify_database_state(
            test_customer_id,
            test_store_id,
            {
                "cart_abandonment": True,
                "browse_abandonment": True,
                "post_purchase": True,
                "repeat_purchase": True,
                "marketing": True,
                "all_marketing": True
            }
        )
        
        if not success:
            print(f"❌ Database verification failed: {msg}")
            return False
        
        # Check for resubscribe log entry
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT COUNT(*) FROM unsubscribe_logs 
                WHERE customer_id = :customer_id AND action = 'resubscribe'
            """), {"customer_id": test_customer_id})
            log_count = result.fetchone()[0]
        
        print(f"✅ Status: 200 OK")
        print(f"✅ Response: {data.get('message')}")
        print(f"✅ All preferences set to True")
        print(f"✅ Resubscribe log entries: {log_count}")
        
        return True
        
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


def test_invalid_token():
    """Test with invalid token - should return 403"""
    print("\n🧪 Test 6: Invalid token - should return 403")
    print("-" * 60)
    
    url = f"{BASE_URL}{API_PREFIX}/unsubscribe/customer/{test_customer_id}/preferences"
    params = {"token": "invalid_token_12345"}
    
    try:
        response = session.get(url, params=params, timeout=10)
        
        if response.status_code != 403:
            print(f"❌ Expected 403, got {response.status_code}")
            print(f"   Response: {response.text}")
            return False
        
        print(f"✅ Status: 403 Forbidden (correct)")
        print(f"✅ Invalid token correctly rejected")
        
        return True
        
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


def cleanup_test_data():
    """Reset test customer preferences to original state."""
    print("\n🧹 Cleaning up test data...")
    print("-" * 60)
    
    try:
        with engine.connect() as conn:
            # Reset preferences to all true
            conn.execute(text("""
                UPDATE email_preferences
                SET cart_abandonment = true,
                    browse_abandonment = true,
                    post_purchase = true,
                    repeat_purchase = true,
                    marketing = true,
                    all_marketing = true,
                    unsubscribed_at = NULL,
                    unsubscribe_reason = NULL
                WHERE customer_id = :customer_id
            """), {"customer_id": test_customer_id})
            conn.commit()
        
        print("✅ Test customer preferences reset to default")
        
    except Exception as e:
        print(f"⚠️  Cleanup warning: {e}")


def run_all_tests():
    """Run all tests and report results."""
    print("\n" + "=" * 70)
    print("🚀 Unsubscribe API Live Tests")
    print("=" * 70)
    print(f"Base URL: {BASE_URL}")
    print(f"Database: Local PostgreSQL (intelligent_sales_marketing)")
    print("=" * 70)
    
    global results
    
    # Setup
    if not setup_test_data():
        print("\n❌ Test setup failed. Exiting.")
        return 1
    
    # Run tests
    tests = [
        ("GET Preferences", test_get_preferences),
        ("Update Single Preference", test_update_single_preference),
        ("Update Multiple Preferences", test_update_multiple_preferences),
        ("Unsubscribe All", test_unsubscribe_all),
        ("Resubscribe", test_resubscribe),
        ("Invalid Token", test_invalid_token),
    ]
    
    for test_name, test_func in tests:
        try:
            success = test_func()
            results.append((test_name, success))
        except Exception as e:
            print(f"\n❌ {test_name} FAILED with exception: {e}")
            results.append((test_name, False))
    
    # Cleanup
    cleanup_test_data()
    
    # Summary
    print("\n" + "=" * 70)
    print("📊 Test Results Summary")
    print("=" * 70)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name:<40} {status}")
    
    print("-" * 70)
    print(f"Total: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed.")
        return 1


if __name__ == "__main__":
    exit_code = run_all_tests()
    sys.exit(exit_code)
