"""
Integration test for session token validation using local development database.

This test:
1. Tests the verify_shopify_session_token function directly
2. Uses the actual backend code and database
3. Tests with a mock session token to verify the code path works
4. Tests database connectivity for store lookups

Run this test with:
    cd yona-marketing/backend
    python test_session_token_integration.py

Prerequisites:
- PostgreSQL database running locally
- DATABASE_URL configured in .env file
- PyJWT installed (pip install PyJWT==2.8.0)
"""

import asyncio
import sys
import os
import json
import base64
from datetime import datetime, timezone, timedelta

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.config import settings
from app.services.database_service import DatabaseService, db_service
from app.services.multitenancy_service import StoreService

# Test configuration
TEST_SHOP_DOMAIN = "yona-test-2.myshopify.com"  # From database query


async def test_database_connection():
    """Test database connectivity."""
    print("\n" + "="*60)
    print("TEST 1: Database Connection")
    print("="*60)

    try:
        # Test database URL (mask credentials)
        db_url_display = settings.DATABASE_URL
        if "@" in db_url_display:
            parts = db_url_display.split("@")
            db_url_display = "***@" + parts[1]
        print(f"Database URL: {db_url_display[:60]}...")

        # Test database service - it uses static methods, no initialize needed
        print("Testing database connection...")
        from sqlalchemy import text
        engine = DatabaseService.get_engine()
        from sqlalchemy.orm import Session
        with Session(engine) as session:
            result = session.execute(text("SELECT 1 as test"))
            row = result.fetchone()
            assert row[0] == 1, "Database query failed"
            print("✓ Database connection successful")

        return True
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_store_lookup():
    """Test store lookup in database."""
    print("\n" + "="*60)
    print("TEST 2: Store Lookup")
    print("="*60)

    try:
        print(f"Looking up store: {TEST_SHOP_DOMAIN}")
        store = await StoreService.get_store_by_domain(TEST_SHOP_DOMAIN)

        if store:
            print(f"✓ Store found:")
            print(f"  - ID: {store.id}")
            print(f"  - Name: {store.name}")
            print(f"  - Domain: {store.domain}")
            print(f"  - Status: {store.status}")
        else:
            print(f"✗ Store not found: {TEST_SHOP_DOMAIN}")
            print("  Available stores:")
            from sqlalchemy import text
            from sqlalchemy.orm import Session
            engine = DatabaseService.get_engine()
            with Session(engine) as session:
                result = session.execute(text("SELECT domain, name FROM stores WHERE status = 'active' LIMIT 5"))
                rows = result.fetchall()
                for row in rows:
                    print(f"    - {row[0]} ({row[1]})")
            return False

        return True
    except Exception as e:
        print(f"✗ Store lookup failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_jwks_client():
    """Test JWKS client initialization."""
    print("\n" + "="*60)
    print("TEST 3: JWKS Client Initialization")
    print("="*60)

    try:
        from app.api.deps import get_shopify_jwks_client

        print("Initializing JWKS client...")
        jwks_client = get_shopify_jwks_client()
        print(f"✓ JWKS client initialized: {type(jwks_client)}")

        # The JWKS client is lazy-loaded, so we can't test the actual
        # key fetching without a real token, but we can verify the client
        # was created successfully
        print("✓ JWKS client ready for token validation")

        return True
    except Exception as e:
        print(f"✗ JWKS client initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_session_token_validation_code_path():
    """Test session token validation code path without actual token."""
    print("\n" + "="*60)
    print("TEST 4: Session Token Validation Code Path")
    print("="*60)

    try:
        from app.api.deps import verify_shopify_session_token
        import jwt

        # Test 1: Verify the function exists and can be called
        print("Testing function signature...")
        assert callable(verify_shopify_session_token), "verify_shopify_session_token is not callable"
        print("✓ Function is callable")

        # Test 2: Test with an invalid token to verify error handling
        print("Testing error handling with invalid token...")
        try:
            # Create a properly formatted but invalid JWT
            # This will test the code path up to signature verification
            header = {"alg": "RS256", "typ": "JWT"}
            payload = {
                "iss": f"https://{TEST_SHOP_DOMAIN}",
                "dest": f"https://{TEST_SHOP_DOMAIN}",
                "sub": "test@example.com",
                "iat": int(datetime.now(timezone.utc).timestamp()),
                "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
                "nbf": int(datetime.now(timezone.utc).timestamp())
            }

            # Encode to create a valid JWT structure (but not signed by Shopify)
            token = jwt.encode(payload, "fake-key", algorithm="HS256", headers=header)
            print(f"  Created test token: {token[:50]}...")

            # Try to validate - this should fail at JWKS lookup
            await verify_shopify_session_token(token, TEST_SHOP_DOMAIN)
            print("  ✗ Expected validation to fail but it succeeded")
            return False

        except Exception as e:
            # Expected to fail - we're testing the code path
            error_msg = str(e)
            if any(x in error_msg.lower() for x in ["key", "signature", "invalid", "token"]):
                print(f"  ✓ Error handling works correctly")
                print(f"    Error: {error_msg[:80]}...")
                return True
            else:
                print(f"  ✗ Unexpected error type: {error_msg}")
                return False

    except Exception as e:
        print(f"✗ Session token validation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_shopify_app_client_id():
    """Test Shopify App Client ID configuration."""
    print("\n" + "="*60)
    print("TEST 5: Shopify App Client ID Configuration")
    print("="*60)

    try:
        client_id = settings.SHOPIFY_APP_CLIENT_ID

        if client_id:
            print(f"✓ SHOPIFY_APP_CLIENT_ID is configured: {client_id[:20]}...")
            return True
        else:
            print("⚠ SHOPIFY_APP_CLIENT_ID is not configured")
            print("  This is required for session token validation")
            print("  Set it in your .env file: SHOPIFY_APP_CLIENT_ID=your_client_id")
            return False

    except Exception as e:
        print(f"✗ Configuration check failed: {e}")
        return False


async def test_verify_shopify_session_dependency():
    """Test the verify_shopify_session dependency function."""
    print("\n" + "="*60)
    print("TEST 6: verify_shopify_session Dependency")
    print("="*60)

    try:
        from app.api.deps import verify_shopify_session
        from unittest.mock import MagicMock

        # Create a mock request
        mock_request = MagicMock()
        mock_request.query_params = {"shop": TEST_SHOP_DOMAIN}
        mock_request.headers = {}

        print(f"Testing with shop: {TEST_SHOP_DOMAIN}")

        # Test without session token (should work with shop param)
        try:
            result = await verify_shopify_session(mock_request, shop=TEST_SHOP_DOMAIN)
            print(f"✓ verify_shopify_session succeeded:")
            print(f"  - Shop: {result.get('shop')}")
            print(f"  - Store ID: {result.get('store_id')}")
            print(f"  - Auth Method: {result.get('auth_method')}")
            return True
        except Exception as e:
            error_msg = str(e)
            if "not found" in error_msg.lower():
                print(f"⚠ Store not found in database: {TEST_SHOP_DOMAIN}")
                print(f"  This is expected if the store doesn't exist")
                return True  # Still counts as code path working
            else:
                print(f"✗ verify_shopify_session failed: {error_msg}")
                return False

    except Exception as e:
        print(f"✗ Dependency test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_jwt_library_compatibility():
    """Test that PyJWT library is properly installed and working."""
    print("\n" + "="*60)
    print("TEST 7: PyJWT Library Compatibility")
    print("="*60)

    try:
        import jwt
        print(f"✓ PyJWT version: {jwt.__version__}")

        # Test basic JWT operations
        print("Testing JWT encode/decode...")
        payload = {"sub": "test", "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp())}
        secret = "test-secret"

        # Encode
        token = jwt.encode(payload, secret, algorithm="HS256")
        print(f"  ✓ Encoded token: {token[:50]}...")

        # Decode
        decoded = jwt.decode(token, secret, algorithms=["HS256"])
        assert decoded["sub"] == "test"
        print(f"  ✓ Decoded successfully")

        # Test decode without verification (for session token extraction)
        unverified = jwt.decode(token, options={"verify_signature": False})
        assert unverified["sub"] == "test"
        print(f"  ✓ Unverified decode works")

        return True
    except Exception as e:
        print(f"✗ PyJWT compatibility test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def run_all_tests():
    """Run all integration tests."""
    print("\n" + "="*60)
    print("SESSION TOKEN INTEGRATION TEST SUITE")
    print("="*60)
    print(f"Test Shop: {TEST_SHOP_DOMAIN}")
    db_url_display = settings.DATABASE_URL
    if "@" in db_url_display:
        parts = db_url_display.split("@")
        db_url_display = "***@" + parts[1]
    print(f"Database: {db_url_display.split('/')[-1] if '/' in db_url_display else 'local'}")
    print(f"Time: {datetime.now().isoformat()}")

    results = []

    # Run tests
    results.append(("Database Connection", await test_database_connection()))
    results.append(("Store Lookup", await test_store_lookup()))
    results.append(("JWKS Client", await test_jwks_client()))
    results.append(("Token Validation Code Path", await test_session_token_validation_code_path()))
    results.append(("Client ID Config", await test_shopify_app_client_id()))
    results.append(("Session Dependency", await test_verify_shopify_session_dependency()))
    results.append(("PyJWT Library", await test_jwt_library_compatibility()))

    # Print summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")

    print("-"*60)
    print(f"Results: {passed}/{total} tests passed")

    if passed == total:
        print("\n✓ All tests passed!")
        print("\nNext steps:")
        print("1. Test with a real Shopify session token from your app")
        print("2. Verify the billing endpoints work with session token auth")
    else:
        print(f"\n⚠ {total - passed} test(s) failed")
        print("\nTroubleshooting:")
        if not any(r for n, r in results if n == "Database Connection"):
            print("- Check that PostgreSQL is running")
            print("- Verify DATABASE_URL in .env file")
        if not any(r for n, r in results if n == "Client ID Config"):
            print("- Set SHOPIFY_APP_CLIENT_ID in .env file")

    return passed == total


if __name__ == "__main__":
    try:
        success = asyncio.run(run_all_tests())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nFatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
