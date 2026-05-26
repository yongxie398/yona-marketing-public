#!/usr/bin/env python3
"""
Test Suite for normalize_boolean() Function

Tests the normalization of various input types to boolean values.
This function is critical for handling Shopify webhook data where
boolean fields like accepts_marketing may come as strings.

Usage:
    cd yona-marketing/backend
    python tests/test_normalize_boolean.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.event_processor import normalize_boolean


class NormalizeBooleanTester:
    """Test suite for normalize_boolean function."""
    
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
    
    # ==================== TEST: Boolean Inputs ====================
    
    def test_boolean_true(self):
        """Test normalize_boolean with True input."""
        print("\n" + "="*80)
        print("TEST: Boolean True Input")
        print("="*80)
        
        result = normalize_boolean(True)
        
        if result is True:
            self.record_result("Boolean True", True)
        else:
            self.record_result("Boolean True", False, f"Expected True, got {result}")
    
    def test_boolean_false(self):
        """Test normalize_boolean with False input."""
        print("\n" + "="*80)
        print("TEST: Boolean False Input")
        print("="*80)
        
        result = normalize_boolean(False)
        
        if result is False:
            self.record_result("Boolean False", True)
        else:
            self.record_result("Boolean False", False, f"Expected False, got {result}")
    
    # ==================== TEST: String Inputs ====================
    
    def test_string_true_lowercase(self):
        """Test normalize_boolean with 'true' string."""
        print("\n" + "="*80)
        print("TEST: String 'true' (lowercase)")
        print("="*80)
        
        result = normalize_boolean("true")
        
        if result is True:
            self.record_result("String 'true' lowercase", True)
        else:
            self.record_result("String 'true' lowercase", False, f"Expected True, got {result}")
    
    def test_string_true_uppercase(self):
        """Test normalize_boolean with 'TRUE' string."""
        print("\n" + "="*80)
        print("TEST: String 'TRUE' (uppercase)")
        print("="*80)
        
        result = normalize_boolean("TRUE")
        
        if result is True:
            self.record_result("String 'TRUE' uppercase", True)
        else:
            self.record_result("String 'TRUE' uppercase", False, f"Expected True, got {result}")
    
    def test_string_true_mixed_case(self):
        """Test normalize_boolean with 'True' string."""
        print("\n" + "="*80)
        print("TEST: String 'True' (mixed case)")
        print("="*80)
        
        result = normalize_boolean("True")
        
        if result is True:
            self.record_result("String 'True' mixed case", True)
        else:
            self.record_result("String 'True' mixed case", False, f"Expected True, got {result}")
    
    def test_string_false_lowercase(self):
        """Test normalize_boolean with 'false' string."""
        print("\n" + "="*80)
        print("TEST: String 'false' (lowercase)")
        print("="*80)
        
        result = normalize_boolean("false")
        
        if result is False:
            self.record_result("String 'false' lowercase", True)
        else:
            self.record_result("String 'false' lowercase", False, f"Expected False, got {result}")
    
    def test_string_false_uppercase(self):
        """Test normalize_boolean with 'FALSE' string."""
        print("\n" + "="*80)
        print("TEST: String 'FALSE' (uppercase)")
        print("="*80)
        
        result = normalize_boolean("FALSE")
        
        if result is False:
            self.record_result("String 'FALSE' uppercase", True)
        else:
            self.record_result("String 'FALSE' uppercase", False, f"Expected False, got {result}")
    
    def test_string_false_mixed_case(self):
        """Test normalize_boolean with 'False' string."""
        print("\n" + "="*80)
        print("TEST: String 'False' (mixed case)")
        print("="*80)
        
        result = normalize_boolean("False")
        
        if result is False:
            self.record_result("String 'False' mixed case", True)
        else:
            self.record_result("String 'False' mixed case", False, f"Expected False, got {result}")
    
    # ==================== TEST: Numeric Strings ====================
    
    def test_string_one(self):
        """Test normalize_boolean with '1' string."""
        print("\n" + "="*80)
        print("TEST: String '1'")
        print("="*80)
        
        result = normalize_boolean("1")
        
        if result is True:
            self.record_result("String '1'", True)
        else:
            self.record_result("String '1'", False, f"Expected True, got {result}")
    
    def test_string_zero(self):
        """Test normalize_boolean with '0' string."""
        print("\n" + "="*80)
        print("TEST: String '0'")
        print("="*80)
        
        result = normalize_boolean("0")
        
        if result is False:
            self.record_result("String '0'", True)
        else:
            self.record_result("String '0'", False, f"Expected False, got {result}")
    
    # ==================== TEST: None Input ====================
    
    def test_none_input(self):
        """Test normalize_boolean with None input."""
        print("\n" + "="*80)
        print("TEST: None Input")
        print("="*80)
        
        result = normalize_boolean(None)
        
        if result is False:
            self.record_result("None input", True)
        else:
            self.record_result("None input", False, f"Expected False, got {result}")
    
    # ==================== TEST: Other Truthy Values ====================
    
    def test_string_yes(self):
        """Test normalize_boolean with 'yes' string."""
        print("\n" + "="*80)
        print("TEST: String 'yes'")
        print("="*80)
        
        result = normalize_boolean("yes")
        
        if result is True:
            self.record_result("String 'yes'", True)
        else:
            self.record_result("String 'yes'", False, f"Expected True, got {result}")
    
    def test_string_on(self):
        """Test normalize_boolean with 'on' string."""
        print("\n" + "="*80)
        print("TEST: String 'on'")
        print("="*80)
        
        result = normalize_boolean("on")
        
        if result is True:
            self.record_result("String 'on'", True)
        else:
            self.record_result("String 'on'", False, f"Expected True, got {result}")
    
    def test_integer_one(self):
        """Test normalize_boolean with integer 1."""
        print("\n" + "="*80)
        print("TEST: Integer 1")
        print("="*80)
        
        result = normalize_boolean(1)
        
        if result is True:
            self.record_result("Integer 1", True)
        else:
            self.record_result("Integer 1", False, f"Expected True, got {result}")
    
    def test_non_empty_string(self):
        """Test normalize_boolean with non-empty string (not in true values)."""
        print("\n" + "="*80)
        print("TEST: Non-empty string 'hello' (not a recognized true value)")
        print("="*80)
        
        result = normalize_boolean("hello")
        
        # Only specific strings are considered True: 'true', '1', 'yes', 'on'
        # Other non-empty strings should return False
        if result is False:
            self.record_result("Non-empty string (unrecognized)", True)
        else:
            self.record_result("Non-empty string (unrecognized)", False, f"Expected False, got {result}")
    
    # ==================== TEST: Other Falsy Values ====================
    
    def test_empty_string(self):
        """Test normalize_boolean with empty string."""
        print("\n" + "="*80)
        print("TEST: Empty string ''")
        print("="*80)
        
        result = normalize_boolean("")
        
        if result is False:
            self.record_result("Empty string", True)
        else:
            self.record_result("Empty string", False, f"Expected False, got {result}")
    
    def test_integer_zero(self):
        """Test normalize_boolean with integer 0."""
        print("\n" + "="*80)
        print("TEST: Integer 0")
        print("="*80)
        
        result = normalize_boolean(0)
        
        if result is False:
            self.record_result("Integer 0", True)
        else:
            self.record_result("Integer 0", False, f"Expected False, got {result}")
    
    def test_string_no(self):
        """Test normalize_boolean with 'no' string."""
        print("\n" + "="*80)
        print("TEST: String 'no'")
        print("="*80)
        
        result = normalize_boolean("no")
        
        if result is False:
            self.record_result("String 'no'", True)
        else:
            self.record_result("String 'no'", False, f"Expected False, got {result}")
    
    def test_string_off(self):
        """Test normalize_boolean with 'off' string."""
        print("\n" + "="*80)
        print("TEST: String 'off'")
        print("="*80)
        
        result = normalize_boolean("off")
        
        if result is False:
            self.record_result("String 'off'", True)
        else:
            self.record_result("String 'off'", False, f"Expected False, got {result}")
    
    # ==================== RUN ALL TESTS ====================
    
    def run_all_tests(self):
        """Run all tests and print summary."""
        print("\n" + "="*80)
        print("NORMALIZE_BOOLEAN() TEST SUITE")
        print("="*80)
        print("\nTesting boolean normalization for Shopify webhook data handling")
        print("This ensures accepts_marketing strings are properly converted to booleans")
        
        # Boolean inputs
        self.test_boolean_true()
        self.test_boolean_false()
        
        # String inputs
        self.test_string_true_lowercase()
        self.test_string_true_uppercase()
        self.test_string_true_mixed_case()
        self.test_string_false_lowercase()
        self.test_string_false_uppercase()
        self.test_string_false_mixed_case()
        
        # Numeric strings
        self.test_string_one()
        self.test_string_zero()
        
        # None input
        self.test_none_input()
        
        # Other truthy values
        self.test_string_yes()
        self.test_string_on()
        self.test_integer_one()
        self.test_non_empty_string()
        
        # Other falsy values
        self.test_empty_string()
        self.test_integer_zero()
        self.test_string_no()
        self.test_string_off()
        
        # Print summary
        self.print_summary()
    
    def print_summary(self):
        """Print test summary."""
        print("\n" + "="*80)
        print("TEST SUMMARY")
        print("="*80)
        
        total = len(self.test_results)
        passed = sum(1 for r in self.test_results if r["passed"])
        failed = total - passed
        
        print(f"\nTotal tests: {total}")
        print(f"Passed: {passed} ✅")
        print(f"Failed: {failed} ❌")
        
        if failed > 0:
            print("\nFailed tests:")
            for result in self.test_results:
                if not result["passed"]:
                    print(f"  ❌ {result['test']}")
                    if result["details"]:
                        print(f"     Details: {result['details']}")
        
        print("\n" + "="*80)
        
        return failed == 0


def main():
    """Main entry point."""
    tester = NormalizeBooleanTester()
    success = tester.run_all_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
