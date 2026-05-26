"""Test script for Shopify Partner API integration"""
import asyncio
import sys
import traceback
from app.core.config import settings
from app.services.shopify_billing_service import ShopifyBillingService

async def test_1_configuration():
    """Test 1: Partner API Configuration Verification"""
    print("\n=== Test 1: Partner API Configuration Verification ===")
    print(f"PARTNER_API_TOKEN configured: {bool(settings.SHOPIFY_PARTNER_API_TOKEN)}")
    print(f"PARTNER_ORG_ID configured: {bool(settings.SHOPIFY_PARTNER_ORG_ID)}")
    print(f"PARTNER_APP_ID: {settings.SHOPIFY_PARTNER_APP_ID}")
    print(f"PARTNER_API_VERSION: {settings.SHOPIFY_PARTNER_API_VERSION}")
    
    if settings.SHOPIFY_PARTNER_API_TOKEN and settings.SHOPIFY_PARTNER_ORG_ID and settings.SHOPIFY_PARTNER_APP_ID:
        print("\n✓ Test 1: PASSED - All configuration values loaded correctly")
        return True
    else:
        print("\n✗ Test 1: FAILED - Missing required configuration")
        return False

async def test_2_connectivity():
    """Test 2: Partner API Connectivity Test"""
    print("\n=== Test 2: Partner API Connectivity ===")
    query = """
    query {
        __schema {
            queryType {
                name
            }
        }
    }
    """
    try:
        result = await ShopifyBillingService._make_partner_graphql_request(
            query=query,
            log_request=True
        )
        print("\n✓ Test 2: PASSED - Partner API connectivity successful")
        print(f"Response: {result}")
        return True
    except Exception as e:
        print(f"\n✗ Test 2: FAILED")
        print(f"Error: {e}")
        traceback.print_exc()
        return False

async def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("SHOPIFY PARTNER API TEST SUITE")
    print("=" * 60)
    
    results = []
    
    # Test 1: Configuration
    results.append(("Configuration", await test_1_configuration()))
    
    # Test 2: Connectivity (only if config passed)
    if results[0][1]:
        results.append(("Connectivity", await test_2_connectivity()))
    else:
        print("\n⚠ Skipping connectivity test due to configuration failure")
        results.append(("Connectivity", False))
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    for name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"{name}: {status}")
    
    all_passed = all(r[1] for r in results)
    print("\n" + ("✓ All tests passed!" if all_passed else "✗ Some tests failed"))
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    exit_code = asyncio.run(run_all_tests())
    sys.exit(exit_code)
