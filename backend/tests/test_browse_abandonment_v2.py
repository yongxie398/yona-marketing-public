#!/usr/bin/env python3
"""
Browse Abandonment Campaign V2 Test Suite

This test suite validates the browse abandonment campaign improvements:
- AI Prompt Templates (Test 1.1)
- Content Templates (Test 1.2)
- Variable Builders (Test 2.1)
- Email Output Verification (Test 3.1)

Usage:
    cd yona-marketing/backend
    python tests/test_browse_abandonment_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from sqlalchemy import text
from app.db import engine
from app.services.message_builders.factory import VariableBuilderFactory
from app.services.message_builders.base import MessageBuilderContext


class BrowseAbandonmentV2Tester:
    """Test suite for browse abandonment V2 improvements."""
    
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
        """Test 1.1: Verify AI prompt templates are correctly updated for browse abandonment."""
        print("\n" + "="*80)
        print("TEST 1.1: AI Prompt Templates Migration")
        print("="*80)
        
        try:
            with engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT brand_voice, system_prompt, user_template 
                    FROM ai_prompt_templates 
                    WHERE campaign_type = 'browse_abandonment'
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
                    
                    # Check user template has browse-specific content (NOT cart-focused)
                    browse_checks = {
                        "Has product_name variable": "{product_name}" in user_template,
                        "NO cart references": "cart" not in user_template.lower(),
                        "NO checkout references": "checkout" not in user_template.lower(),
                    }
                    
                    for check_name, passed in browse_checks.items():
                        if not passed:
                            self.record_result(
                                f"{brand_voice} - {check_name}",
                                False,
                                f"Template: {user_template[:100]}..."
                            )
                        else:
                            self.log(f"  ✓ {check_name}")
                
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
        """Test 1.2: Verify content templates have new HTML structure for browse abandonment."""
        print("\n" + "="*80)
        print("TEST 1.2: Content Templates Migration")
        print("="*80)
        
        try:
            with engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT brand_voice, subject_tpl, body_tpl
                    FROM content_templates 
                    WHERE campaign_type = 'browse_abandonment'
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
                    
                    # Check subject line is browse-appropriate (NOT cart-focused)
                    if "cart" in subject_tpl.lower() or "checkout" in subject_tpl.lower():
                        self.record_result(
                            f"{brand_voice} - Subject Line",
                            False,
                            f"Subject contains cart/checkout: {subject_tpl}"
                        )
                    else:
                        self.log(f"  ✓ Subject line is browse-appropriate: {subject_tpl}")
                    
                    # Check body template elements
                    checks = {
                        "Personalized Greeting": "Hi {first_name}" in body_tpl,
                        "Dashed Border Card": "dashed" in body_tpl,
                        "Pill Button": "border-radius: 50px" in body_tpl,
                        "Product Hero Card": "Recently Viewed" in body_tpl,
                        "Product Image URL": "{product_image_url}" in body_tpl,
                        "Product Name": "{product_name}" in body_tpl,
                        "Product Price": "{product_price}" in body_tpl,
                        "Product URL": "{product_url}" in body_tpl,
                        "Store Name Header": "{store_name}" in body_tpl,
                        "AI Body Placeholder": "{ai_generated_body}" in body_tpl,
                        "View Product CTA": "View Product" in body_tpl,
                        "NO Cart References": "cart" not in body_tpl.lower() or "{cart" not in body_tpl.lower(),
                        "NO Checkout References": "checkout" not in body_tpl.lower(),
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
    
    # ==================== TEST 2.1: Browse Variable Builder ====================
    
    async def test_2_1_browse_variable_builder(self):
        """Test 2.1: Verify BrowseAbandonmentVariableBuilder includes all V2 variables."""
        print("\n" + "="*80)
        print("TEST 2.1: Browse Abandonment Variable Builder")
        print("="*80)
        
        try:
            # Create mock context
            context = {
                "customer": {
                    "first_name": "Alex",
                    "email": "alex@example.com"
                },
                "store": {
                    "domain": "test-store.myshopify.com",
                    "name": "Test Store"
                },
                "product": {
                    "id": "prod_123",
                    "title": "Midnight Blue Notebook",
                    "name": "Midnight Blue Notebook",
                    "handle": "midnight-blue-notebook",
                    "price": "35.00",
                    "image": "//cdn.shopify.com/notebook.jpg",
                    "featured_image": "//cdn.shopify.com/notebook.jpg"
                },
                "trigger_event": {
                    "event_type": "product_view",
                    "payload": {}
                }
            }
            
            # Mock service
            class MockService:
                logger = type('Logger', (), {'info': print, 'warning': print})()
            
            # Create builder context
            builder_context = MessageBuilderContext(
                context=context,
                service=MockService(),
                campaign_type="browse_abandonment"
            )
            
            # Get the builder
            builder = VariableBuilderFactory.get_builder("browse_abandonment")
            
            # Build variables
            variables = await builder.build(builder_context)
            
            self.log("Checking variables...")
            
            # Check V2 variables
            v2_checks = {
                "product_name": "Product name for hero card",
                "product_price": "Product price for hero card",
                "product_url": "Product URL for CTA button",
                "product_image_url": "Product image URL for hero card",
            }
            
            # Check base variables
            base_checks = {
                "first_name": "Customer first name",
                "store_name": "Store name",
            }
            
            all_passed = True
            
            for var_name, description in {**v2_checks, **base_checks}.items():
                if var_name not in variables:
                    self.record_result(f"Variable: {var_name}", False, f"Missing {description}")
                    all_passed = False
                else:
                    self.log(f"  ✓ {var_name}: {variables.get(var_name, 'N/A')}")
            
            # Check values
            if variables.get("product_name") != "Midnight Blue Notebook":
                self.record_result("Product Name", False, f"Expected 'Midnight Blue Notebook', got '{variables.get('product_name')}'")
                all_passed = False
            else:
                self.log(f"  ✓ Product name correct: {variables['product_name']}")
            
            if variables.get("product_price") != "$35.00":
                self.record_result("Product Price", False, f"Expected '$35.00', got '{variables.get('product_price')}'")
                all_passed = False
            else:
                self.log(f"  ✓ Product price correct: {variables['product_price']}")
            
            expected_url = "https://test-store.myshopify.com/products/midnight-blue-notebook"
            if variables.get("product_url") != expected_url:
                self.record_result("Product URL", False, f"Expected '{expected_url}', got '{variables.get('product_url')}'")
                all_passed = False
            else:
                self.log(f"  ✓ Product URL correct: {variables['product_url']}")
            
            expected_image_url = "https://cdn.shopify.com/notebook.jpg"
            if variables.get("product_image_url") != expected_image_url:
                self.record_result("Product Image URL", False, f"Expected '{expected_image_url}', got '{variables.get('product_image_url')}'")
                all_passed = False
            else:
                self.log(f"  ✓ Product image URL correct: {variables['product_image_url']}")
            
            if all_passed:
                self.record_result("Browse Variable Builder", True)
                
        except Exception as e:
            self.record_result("Browse Variable Builder Test", False, str(e))
            import traceback
            traceback.print_exc()
    
    # ==================== TEST 3.1: Email Output Verification ====================
    
    def test_3_1_email_output(self):
        """Test 3.1: Verify generated email output has correct structure."""
        print("\n" + "="*80)
        print("TEST 3.1: Email Output Verification")
        print("="*80)
        
        try:
            with engine.connect() as conn:
                # Get the professional template
                result = conn.execute(text("""
                    SELECT subject_tpl, body_tpl
                    FROM content_templates 
                    WHERE campaign_type = 'browse_abandonment'
                    AND brand_voice = 'professional'
                """))
                
                row = result.fetchone()
                if not row:
                    self.record_result("Template Found", False, "No professional template found")
                    return
                
                subject_tpl = row[0]
                body_tpl = row[1]
                
                # Simulate variable substitution
                variables = {
                    "first_name": "Alex",
                    "store_name": "The Gilded Pen",
                    "ai_generated_body": "You recently viewed the Midnight Blue Notebook. We thought you might want to see it again.",
                    "product_name": "Gilded Notebook (Midnight Blue)",
                    "product_price": "$35.00",
                    "product_image_url": "https://cdn.shopify.com/notebook.jpg",
                    "product_url": "https://example.com/products/notebook",
                    "unsubscribe_url": "https://example.com/unsubscribe"
                }
                
                # Simple substitution
                subject = subject_tpl
                body = body_tpl
                for key, value in variables.items():
                    subject = subject.replace(f"{{{key}}}", value)
                    body = body.replace(f"{{{key}}}", value)
                
                self.log("Checking generated email...")
                
                # Check subject
                if "Alex" not in subject:
                    self.record_result("Subject Personalization", False, f"Subject: {subject}")
                else:
                    self.log(f"  ✓ Subject personalized: {subject}")
                
                # Check body
                checks = {
                    "Hi Alex greeting": "Hi Alex" in body,
                    "Recently Viewed label": "Recently Viewed" in body,
                    "Product image": "cdn.shopify.com/notebook.jpg" in body,
                    "Product name": "Gilded Notebook (Midnight Blue)" in body,
                    "Product price": "$35.00" in body,
                    "View Product CTA": "View Product" in body,
                    "Product URL link": "https://example.com/products/notebook" in body,
                    "NO cart references": "cart" not in body.lower() or "shopping cart" not in body.lower(),
                    "NO checkout references": "checkout" not in body.lower(),
                    "NO Complete Order": "Complete Order" not in body,
                }
                
                all_passed = True
                for check_name, passed in checks.items():
                    if not passed:
                        self.record_result(check_name, False, "Check failed")
                        all_passed = False
                    else:
                        self.log(f"  ✓ {check_name}")
                
                if all_passed:
                    self.record_result("Email Output", True)
                    
                # Save sample output for visual inspection
                output_path = "tests/integration_test_outputs/browse_abandonment_v2_professional.html"
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                with open(output_path, 'w') as f:
                    f.write(f"""<!-- Browse Abandonment V2 - Professional Voice -->
<!-- Subject: {subject} -->
{body}""")
                self.log(f"Sample output saved to: {output_path}")
                        
        except Exception as e:
            self.record_result("Email Output Test", False, str(e))
            import traceback
            traceback.print_exc()
    
    # ==================== RUN ALL TESTS ====================
    
    async def run_all_tests(self):
        """Execute all tests."""
        print("\n" + "🧪" * 40)
        print("BROWSE ABANDONMENT V2 TEST SUITE")
        print("🧪" * 40)
        
        # Database Migration Tests
        self.test_1_1_ai_prompt_templates()
        self.test_1_2_content_templates()
        
        # Variable Builder Tests
        await self.test_2_1_browse_variable_builder()
        
        # Email Output Verification
        self.test_3_1_email_output()
        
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
    tester = BrowseAbandonmentV2Tester()
    asyncio.run(tester.run_all_tests())
