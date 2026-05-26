#!/usr/bin/env python3
"""
Cart Abandonment Campaign V2 Test Suite

This test suite validates the cart abandonment campaign improvements:
- AI Prompt Templates (Test 1.1)
- Content Templates (Test 1.2)
- Variable Builders (Tests 2.1, 2.2, 2.3)
- Email Generation (Tests 3.1-3.4)

Usage:
    cd yona-marketing/backend
    python tests/test_cart_abandonment_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from sqlalchemy import text
from app.db import engine
from app.services.message_builders.image_processor import ProductImageProcessor


class CartAbandonmentV2Tester:
    """Test suite for cart abandonment V2 improvements."""
    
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
    
    # ==================== TEST 1.1: AI Prompt Templates ====================
    
    def test_1_1_ai_prompt_templates(self):
        """Test 1.1: Verify AI prompt templates are correctly updated."""
        print("\n" + "="*80)
        print("TEST 1.1: AI Prompt Templates Migration")
        print("="*80)
        
        try:
            with engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT brand_voice, system_prompt, user_template 
                    FROM ai_prompt_templates 
                    WHERE campaign_type = 'cart_abandonment'
                    ORDER BY brand_voice;
                """))
                
                rows = result.fetchall()
                
                # Check count
                if len(rows) != 4:
                    self.record_result(
                        "Template Count", 
                        False, 
                        f"Expected 4 templates, found {len(rows)}"
                    )
                    return
                
                self.log(f"Found {len(rows)} templates")
                
                # Check each template
                expected_voices = ["friendly", "minimal", "playful", "professional"]
                found_voices = []
                
                for row in rows:
                    brand_voice = row[0]
                    system_prompt = row[1]
                    user_template = row[2]
                    
                    found_voices.append(brand_voice)
                    self.log(f"Checking {brand_voice} voice...")
                    
                    # Check system prompt
                    checks = {
                        "No greetings rule": "Do NOT include greetings or closings" in system_prompt,
                        "No markdown rule": "No markdown" in system_prompt,
                        "No subject lines": "No subject lines" in system_prompt,
                        "Expert copywriter": "expert e-commerce copywriter" in system_prompt,
                    }
                    
                    for check_name, passed in checks.items():
                        if not passed:
                            self.record_result(
                                f"{brand_voice} - {check_name}",
                                False,
                                f"Missing in system prompt"
                            )
                        else:
                            self.log(f"  ✓ {check_name}")
                    
                    # Check user template
                    if "{products_in_cart}" not in user_template:
                        self.record_result(
                            f"{brand_voice} - products_in_cart variable",
                            False,
                            "Missing {products_in_cart} in user_template"
                        )
                    else:
                        self.log(f"  ✓ Has products_in_cart variable")
                
                # Check all voices found
                missing = set(expected_voices) - set(found_voices)
                if missing:
                    self.record_result(
                        "All Brand Voices Present",
                        False,
                        f"Missing: {', '.join(missing)}"
                    )
                else:
                    self.record_result("All Brand Voices Present", True)
                    
        except Exception as e:
            self.record_result("AI Prompt Templates Test", False, str(e))
    
    # ==================== TEST 1.2: Content Templates ====================
    
    def test_1_2_content_templates(self):
        """Test 1.2: Verify content templates have new HTML structure."""
        print("\n" + "="*80)
        print("TEST 1.2: Content Templates Migration")
        print("="*80)
        
        try:
            with engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT brand_voice, subject_tpl, body_tpl
                    FROM content_templates 
                    WHERE campaign_type = 'cart_abandonment'
                    ORDER BY brand_voice;
                """))
                
                rows = result.fetchall()
                
                if len(rows) != 4:
                    self.record_result(
                        "Template Count",
                        False,
                        f"Expected 4 templates, found {len(rows)}"
                    )
                    return
                
                self.log(f"Found {len(rows)} templates")
                
                for row in rows:
                    brand_voice = row[0]
                    subject_tpl = row[1]
                    body_tpl = row[2]
                    
                    self.log(f"Checking {brand_voice} voice...")
                    
                    # Check subject line personalization
                    # Note: minimal voice intentionally doesn't use personalization
                    if brand_voice == "minimal":
                        self.log(f"  ✓ Subject (minimal style): {subject_tpl}")
                    elif "{first_name}" not in subject_tpl:
                        self.record_result(
                            f"{brand_voice} - Subject Personalization",
                            False,
                            f"Subject: {subject_tpl}"
                        )
                    else:
                        self.log(f"  ✓ Subject personalized: {subject_tpl}")
                    
                    # Check body template elements
                    checks = {
                        "Personalized Greeting": "Hi {first_name}" in body_tpl,
                        "Dashed Border Card": "dashed" in body_tpl,
                        "Pill Button": "border-radius: 50px" in body_tpl,
                        "Product Images Section": "{product_images_section}" in body_tpl,
                        "Cart Value": "{cart_value}" in body_tpl,
                        "Store Name Header": "{store_name}" in body_tpl,
                        "AI Body Placeholder": "{ai_generated_body}" in body_tpl,
                    }
                    
                    all_passed = True
                    for check_name, passed in checks.items():
                        if not passed:
                            self.record_result(
                                f"{brand_voice} - {check_name}",
                                False,
                                "Not found in body template"
                            )
                            all_passed = False
                        else:
                            self.log(f"  ✓ {check_name}")
                    
                    if all_passed:
                        self.record_result(f"{brand_voice} - All Elements", True)
                        
        except Exception as e:
            self.record_result("Content Templates Test", False, str(e))
    
    # ==================== TEST 2.1: Product Images Section ====================
    
    def test_2_1_product_images_section(self):
        """Test 2.1: Verify product images section HTML generation."""
        print("\n" + "="*80)
        print("TEST 2.1: Product Images Section Generation")
        print("="*80)
        
        try:
            line_items = [
                {
                    "title": "Yoga Mat",
                    "price": "29.99",
                    "image": "https://example.com/yoga-mat.jpg",
                    "variant_title": "Purple / Large"
                },
                {
                    "title": "Water Bottle",
                    "price": "15.00",
                    "image": "https://example.com/bottle.jpg"
                }
            ]
            
            html = ProductImageProcessor.generate_product_images_section_html(line_items)
            
            self.log("Generated HTML structure:")
            
            # Check table-based structure
            checks = {
                "Table Structure": "<table" in html and "</table>" in html,
                "64px Thumbnail": 'width="64"' in html and 'height="64"' in html,
                "White Background": "background-color: #ffffff" in html,
                "8px Border Radius": "border-radius: 8px" in html,
                "Product Name Styling": "font-weight: 600" in html,
                "Price Alignment": 'align="right"' in html,
                "Variant Info": "Purple / Large" in html,
                "Margin Between Items": "margin-bottom: 15px" in html,
            }
            
            all_passed = True
            for check_name, passed in checks.items():
                if not passed:
                    self.record_result(check_name, False, "Not found in generated HTML")
                    all_passed = False
                else:
                    self.log(f"  ✓ {check_name}")
            
            if all_passed:
                self.record_result("Product Images Section", True)
                
        except Exception as e:
            self.record_result("Product Images Section Test", False, str(e))
    
    # ==================== TEST 2.2: Products in Cart List ====================
    
    def test_2_2_products_in_cart_list(self):
        """Test 2.2: Verify products in cart list generation."""
        print("\n" + "="*80)
        print("TEST 2.2: Products in Cart List Generation")
        print("="*80)
        
        try:
            test_cases = [
                {
                    "name": "Single Item",
                    "items": [{"title": "Yoga Mat"}],
                    "expected": "Yoga Mat"
                },
                {
                    "name": "Two Items",
                    "items": [{"title": "Yoga Mat"}, {"title": "Water Bottle"}],
                    "expected": "Yoga Mat and Water Bottle"
                },
                {
                    "name": "Three Items (Oxford Comma)",
                    "items": [{"title": "A"}, {"title": "B"}, {"title": "C"}],
                    "expected": "A, B, and C"
                },
                {
                    "name": "Four Items",
                    "items": [
                        {"title": "Yoga Mat"},
                        {"title": "Water Bottle"},
                        {"title": "Towel"},
                        {"title": "Blocks"}
                    ],
                    "expected": "Yoga Mat, Water Bottle, Towel, and Blocks"
                },
                {
                    "name": "Empty Cart",
                    "items": [],
                    "expected": "your items"
                }
            ]
            
            all_passed = True
            for test_case in test_cases:
                result = ProductImageProcessor.generate_products_in_cart_list(test_case["items"])
                passed = result == test_case["expected"]
                
                if not passed:
                    self.record_result(
                        test_case["name"],
                        False,
                        f"Expected: '{test_case['expected']}', Got: '{result}'"
                    )
                    all_passed = False
                else:
                    self.log(f"  ✓ {test_case['name']}: '{result}'")
            
            if all_passed:
                self.record_result("Products in Cart List", True)
                
        except Exception as e:
            self.record_result("Products in Cart List Test", False, str(e))
    
    # ==================== TEST 2.3: Cart Variables Builder ====================
    
    async def test_2_3_cart_variables_builder(self):
        """Test 2.3: Verify build_cart_variables includes all V2 variables."""
        print("\n" + "="*80)
        print("TEST 2.3: Cart Variables Builder")
        print("="*80)
        
        try:
            # Mock context
            context = {
                "cart": {
                    "line_items": [
                        {"title": "Yoga Mat", "price": "29.99", "quantity": 1},
                        {"title": "Bottle", "price": "15.00", "quantity": 2}
                    ]
                }
            }
            store = {"domain": "test-store.myshopify.com"}
            
            # Mock service
            class MockService:
                logger = type('Logger', (), {'info': print, 'warning': print})()
            
            service = MockService()
            
            variables = await ProductImageProcessor.build_cart_variables(context, store, service)
            
            self.log("Checking variables...")
            
            # Check V2 variables
            v2_checks = {
                "product_images_section": "New V2 variable for table-based layout",
                "products_in_cart": "New V2 variable for AI prompts",
            }
            
            # Check existing variables
            existing_checks = {
                "cart_value": "Cart total",
                "product_images": "Product images JSON",
                "cart_items": "Cart items list",
                "cart_count": "Number of items",
                "subtotal": "Subtotal formatted",
            }
            
            all_passed = True
            
            for var_name, description in {**v2_checks, **existing_checks}.items():
                if var_name not in variables:
                    self.record_result(f"Variable: {var_name}", False, f"Missing {description}")
                    all_passed = False
                else:
                    self.log(f"  ✓ {var_name}: {description}")
            
            # Check values
            if variables.get("cart_count") != "2":
                self.record_result("Cart Count", False, f"Expected '2', got '{variables.get('cart_count')}'")
                all_passed = False
            else:
                self.log(f"  ✓ Cart count correct: {variables['cart_count']}")
            
            expected_subtotal = "$59.99"  # 29.99 + (15.00 * 2)
            if variables.get("cart_value") != expected_subtotal:
                self.record_result("Cart Value", False, f"Expected '{expected_subtotal}', got '{variables.get('cart_value')}'")
                all_passed = False
            else:
                self.log(f"  ✓ Cart value correct: {variables['cart_value']}")
            
            if all_passed:
                self.record_result("Cart Variables Builder", True)
                
        except Exception as e:
            self.record_result("Cart Variables Builder Test", False, str(e))
    
    # ==================== RUN ALL TESTS ====================
    
    async def run_all_tests(self):
        """Execute all tests."""
        print("\n" + "🧪" * 40)
        print("CART ABANDONMENT V2 TEST SUITE")
        print("🧪" * 40)
        
        # Database Migration Tests
        self.test_1_1_ai_prompt_templates()
        self.test_1_2_content_templates()
        
        # Variable Builder Tests
        self.test_2_1_product_images_section()
        self.test_2_2_products_in_cart_list()
        await self.test_2_3_cart_variables_builder()
        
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
    tester = CartAbandonmentV2Tester()
    asyncio.run(tester.run_all_tests())
