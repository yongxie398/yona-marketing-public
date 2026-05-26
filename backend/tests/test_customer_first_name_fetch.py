#!/usr/bin/env python3
"""
Test for customer first name fetching from Shopify API.

This test validates that when a customer's first_name is missing in our database,
the system correctly fetches it from Shopify's GraphQL API.

Usage:
    cd yona-marketing/backend
    python tests/test_customer_first_name_fetch.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

from app.services.context_assembler import ContextAssembler
from app.services.shopify_graphql_service import ShopifyGraphQLService


class TestCustomerFirstNameFetch:
    """Test suite for customer first name fetching from Shopify."""
    
    def __init__(self):
        self.test_results = []
        
    def log(self, message, level="INFO"):
        """Log test message."""
        prefix = {"INFO": "  ℹ️", "PASS": "  ✅", "FAIL": "  ❌", "WARN": "  ⚠️"}.get(level, "  •")
        print(f"{prefix} {message}")
        
    def record_result(self, test_name, passed, details=""):
        """Record test result."""
        self.test_results.append({
            "test": test_name,
            "passed": passed,
            "details": details
        })
        status = "PASS" if passed else "FAIL"
        self.log(f"{test_name}: {status}", status)
        if details:
            self.log(f"  Details: {details}", "INFO")
    
    async def test_1_fetch_first_name_from_shopify(self):
        """Test 1: Verify first name is fetched from Shopify when missing in DB."""
        print("\n" + "="*80)
        print("TEST 1: Fetch First Name from Shopify API")
        print("="*80)
        
        try:
            # Create mock database service
            mock_db = MagicMock()
            
            # Mock customer with missing first_name but with external_customer_id
            mock_customer = MagicMock()
            mock_customer.id = UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c")
            mock_customer.first_name = None  # Missing first name
            mock_customer.external_customer_id = "10230848192800"  # Shopify customer ID
            mock_customer.shopify_customer_id = None
            mock_customer.email = "yongxie398@gmail.com"
            mock_customer.email_opt_in = True
            
            # Mock store with Shopify credentials
            mock_store = MagicMock()
            mock_store.id = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
            mock_store.domain = "yona-prod.myshopify.com"
            mock_store.access_token = "shpat_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
            
            # Setup mock returns
            mock_db.get_customer = AsyncMock(return_value=mock_customer)
            mock_db.get_store = AsyncMock(return_value=mock_store)
            mock_db.update_customer_first_name = AsyncMock(return_value=True)
            mock_db.get_customer_orders = AsyncMock(return_value=[])
            
            # Create context assembler
            assembler = ContextAssembler(mock_db)
            
            # Mock Shopify GraphQL service
            with patch.object(ShopifyGraphQLService, '__init__', return_value=None):
                with patch.object(ShopifyGraphQLService, 'get_customer_details', new_callable=AsyncMock) as mock_get_details:
                    # Mock Shopify API response
                    mock_get_details.return_value = {
                        "id": "gid://shopify/Customer/10230848192800",
                        "first_name": "Yong",
                        "last_name": "Xie",
                        "email": "yongxie398@gmail.com",
                        "email_opt_in": True
                    }
                    
                    # Call the method
                    first_name = await assembler._fetch_customer_first_name_from_shopify(
                        customer_id=UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c"),
                        store_id=UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
                    )
                    
                    # Verify results
                    if first_name == "Yong":
                        self.record_result("First Name Fetched", True, f"Got: '{first_name}'")
                    else:
                        self.record_result("First Name Fetched", False, f"Expected 'Yong', got '{first_name}'")
                    
                    # Verify Shopify API was called with external ID
                    mock_get_details.assert_called_once_with("10230848192800")
                    self.record_result("Shopify API Called with External ID", True)
                    
                    # Verify database was updated
                    mock_db.update_customer_first_name.assert_called_once()
                    self.record_result("Database Updated", True)
                    
        except Exception as e:
            self.record_result("Fetch First Name Test", False, str(e))
            import traceback
            traceback.print_exc()
    
    async def test_2_no_external_customer_id(self):
        """Test 2: Handle case when customer has no external Shopify ID."""
        print("\n" + "="*80)
        print("TEST 2: No External Customer ID")
        print("="*80)
        
        try:
            # Create mock database service
            mock_db = MagicMock()
            
            # Mock customer with missing first_name AND no external_customer_id
            mock_customer = MagicMock()
            mock_customer.id = UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c")
            mock_customer.first_name = None
            mock_customer.external_customer_id = None  # No external ID
            mock_customer.shopify_customer_id = None
            
            # Setup mock returns
            mock_db.get_customer = AsyncMock(return_value=mock_customer)
            
            # Create context assembler
            assembler = ContextAssembler(mock_db)
            
            # Call the method
            first_name = await assembler._fetch_customer_first_name_from_shopify(
                customer_id=UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c"),
                store_id=UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
            )
            
            # Should return empty string when no external ID
            if first_name == "":
                self.record_result("Empty String Returned", True, "Correctly returned empty string when no external ID")
            else:
                self.record_result("Empty String Returned", False, f"Expected empty string, got '{first_name}'")
                
        except Exception as e:
            self.record_result("No External ID Test", False, str(e))
            import traceback
            traceback.print_exc()
    
    async def test_3_shopify_id_normalization(self):
        """Test 3: Verify Shopify ID normalization works correctly."""
        print("\n" + "="*80)
        print("TEST 3: Shopify ID Normalization")
        print("="*80)
        
        try:
            # Test various ID formats
            test_cases = [
                ("10230848192800", "gid://shopify/Customer/10230848192800"),  # Numeric string
                (10230848192800, "gid://shopify/Customer/10230848192800"),    # Integer
                ("gid://shopify/Customer/10230848192800", "gid://shopify/Customer/10230848192800"),  # Already GID
            ]
            
            service = ShopifyGraphQLService("test-store.myshopify.com", "fake-token")
            
            for input_id, expected_gid in test_cases:
                result = service._normalize_customer_gid(input_id)
                if result == expected_gid:
                    self.log(f"✓ {input_id} → {result}")
                else:
                    self.record_result(f"ID Normalization: {input_id}", False, f"Expected {expected_gid}, got {result}")
                    return
            
            # Test UUID rejection
            uuid_result = service._normalize_customer_gid(UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c"))
            if uuid_result is None:
                self.record_result("UUID Rejected", True, "UUID correctly rejected")
            else:
                self.record_result("UUID Rejected", False, f"UUID should be rejected, got {uuid_result}")
                
        except Exception as e:
            self.record_result("ID Normalization Test", False, str(e))
            import traceback
            traceback.print_exc()
    
    async def test_4_build_customer_context_integration(self):
        """Test 4: Full integration test of _build_customer_context with Shopify fetch."""
        print("\n" + "="*80)
        print("TEST 4: Build Customer Context Integration")
        print("="*80)
        
        try:
            # Create mock database service
            mock_db = MagicMock()
            
            # Mock customer with missing first_name
            mock_customer = MagicMock()
            mock_customer.id = UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c")
            mock_customer.first_name = None  # Missing!
            mock_customer.last_name = None
            mock_customer.email = "yongxie398@gmail.com"
            mock_customer.email_opt_in = True
            mock_customer.external_customer_id = "10230848192800"
            mock_customer.shopify_customer_id = None
            
            # Mock store
            mock_store = MagicMock()
            mock_store.domain = "yona-prod.myshopify.com"
            mock_store.access_token = "shpat_xxx"
            
            # Setup mocks
            mock_db.get_customer = AsyncMock(return_value=mock_customer)
            mock_db.get_store = AsyncMock(return_value=mock_store)
            mock_db.get_customer_orders = AsyncMock(return_value=[])
            mock_db.update_customer_first_name = AsyncMock(return_value=True)
            
            # Create context assembler
            assembler = ContextAssembler(mock_db)
            
            # Mock Shopify service
            with patch.object(ShopifyGraphQLService, '__init__', return_value=None):
                with patch.object(ShopifyGraphQLService, 'get_customer_details', new_callable=AsyncMock) as mock_get_details:
                    mock_get_details.return_value = {
                        "first_name": "Yong",
                        "last_name": "Xie",
                        "email": "yongxie398@gmail.com"
                    }
                    
                    # Call _build_customer_context
                    context = await assembler._build_customer_context(
                        customer_id=UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c"),
                        store_id=UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
                    )
                    
                    # Verify context has first_name from Shopify
                    if context.get("first_name") == "Yong":
                        self.record_result("Context Has First Name", True, f"first_name = '{context['first_name']}'")
                    else:
                        self.record_result("Context Has First Name", False, f"Expected 'Yong', got '{context.get('first_name')}'")
                    
                    # Verify other fields
                    if context.get("email") == "yongxie398@gmail.com":
                        self.record_result("Context Has Email", True)
                    else:
                        self.record_result("Context Has Email", False, f"Expected 'yongxie398@gmail.com', got '{context.get('email')}'")
                    
                    if context.get("id") == UUID("0c0aaf31-57ac-4e71-bca8-05820a31ec1c"):
                        self.record_result("Context Has Correct ID", True)
                    else:
                        self.record_result("Context Has Correct ID", False)
                        
        except Exception as e:
            self.record_result("Build Customer Context Integration", False, str(e))
            import traceback
            traceback.print_exc()
    
    async def run_all_tests(self):
        """Execute all tests."""
        print("\n" + "🧪" * 40)
        print("CUSTOMER FIRST NAME FETCH TEST SUITE")
        print("🧪" * 40)
        
        await self.test_1_fetch_first_name_from_shopify()
        await self.test_2_no_external_customer_id()
        await self.test_3_shopify_id_normalization()
        await self.test_4_build_customer_context_integration()
        
        # Print Summary
        print("\n" + "="*80)
        print("TEST SUMMARY")
        print("="*80)
        
        passed = sum(1 for r in self.test_results if r["passed"])
        failed = sum(1 for r in self.test_results if not r["passed"])
        total = len(self.test_results)
        
        print(f"\nTotal Tests: {total}")
        print(f"✅ Passed: {passed}")
        print(f"❌ Failed: {failed}")
        
        if failed > 0:
            print("\nFailed Tests:")
            for result in self.test_results:
                if not result["passed"]:
                    print(f"  ❌ {result['test']}")
                    if result["details"]:
                        print(f"     Details: {result['details']}")
        
        print("\n" + "="*80)
        if failed == 0:
            print("🎉 ALL TESTS PASSED!")
        else:
            print(f"⚠️  {failed} TEST(S) FAILED")
        print("="*80)


if __name__ == "__main__":
    tester = TestCustomerFirstNameFetch()
    asyncio.run(tester.run_all_tests())
