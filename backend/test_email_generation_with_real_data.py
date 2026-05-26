"""
Test email generation with actual store data

This script tests the checkout abandonment email generation using:
- Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
- Real store data from database
- Sample checkout event data
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ''))

import asyncio
from uuid import UUID
from datetime import datetime

from app.db import engine
from sqlalchemy import text
from app.services.template_trigger_service import TemplateTriggerService
from app.utils.markdown_sanitizer import sanitize_email_content


def get_store_data_sync(store_id: str):
    """Get store data from database (sync version)"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, name, domain, platform_store_id
            FROM stores
            WHERE id = :store_id
        """), {"store_id": store_id})
        store = result.fetchone()
        return store


def create_sample_checkout_event():
    """Create a sample checkout_started event payload"""
    return {
        "checkout": {
            "token": "test-checkout-token",
            "recovery_url": "https://yona-prod.myshopify.com/checkouts/test-checkout-token/recover",
            "line_items": [
                {
                    "name": "The Collection Snowboard: Oxygen",
                    "title": "The Collection Snowboard: Oxygen",
                    "price": 1025.00,
                    "quantity": 1,
                    "image_url": "https://cdn.shopify.com/s/files/1/1234/5678/products/snowboard-oxygen.jpg",
                    "variant_title": "Size: 158cm"
                }
            ],
            "subtotal_price": 1025.00,
            "total_price": 1025.00
        }
    }


def test_cart_html_generation():
    """Test cart HTML generation with sample data"""
    print("="*80)
    print("Test 1: Cart Items HTML Generation")
    print("="*80)
    
    service = TemplateTriggerService()
    
    # Create sample cart items
    cart_items = [
        {
            'name': 'The Collection Snowboard: Oxygen',
            'title': 'The Collection Snowboard: Oxygen',
            'price': 1025.00,
            'quantity': 1,
            'image_url': 'https://cdn.shopify.com/s/files/1/1234/5678/products/snowboard-oxygen.jpg',
            'variant_title': 'Size: 158cm'
        }
    ]
    
    print(f"\nGenerating HTML for cart item:")
    print(f"  - Product: {cart_items[0]['name']}")
    print(f"  - Price: ${cart_items[0]['price']}")
    print(f"  - Variant: {cart_items[0]['variant_title']}")
    
    # Generate cart HTML
    cart_html = service._generate_cart_items_html(cart_items)
    
    print("\n--- Generated Cart HTML ---")
    print(cart_html)
    
    # Verify HTML structure
    print("\n--- Verification ---")
    checks = [
        ("The Collection Snowboard: Oxygen", "Product name"),
        ("$1025.00", "Product price"),
        ("Size: 158cm", "Variant"),
        ("snowboard-oxygen.jpg", "Product image"),
    ]

    all_passed = True
    for expected, description in checks:
        if expected in cart_html:
            print(f"✓ PASS: {description} found in HTML")
        else:
            print(f"✗ FAIL: {description} NOT found in HTML (expected: {expected})")
            all_passed = False
    
    # Check for markdown
    if "**" in cart_html or "###" in cart_html:
        print("✗ FAIL: Markdown found in cart HTML!")
        all_passed = False
    else:
        print("✓ PASS: No markdown in cart HTML")
    
    print("\n" + "="*80 + "\n")
    return all_passed


def test_store_data():
    """Test retrieving store data from database"""
    print("="*80)
    print("Test 2: Store Data Retrieval")
    print("="*80)
    
    store_id = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
    
    store = get_store_data_sync(store_id)
    
    if store:
        print(f"✓ Found store:")
        print(f"  - ID: {store.id}")
        print(f"  - Name: {store.name}")
        print(f"  - Domain: {store.domain}")
        print(f"  - Platform Store ID: {store.platform_store_id}")
        
        # Note: "yona-prod" is the actual store name in the database
        print(f"\n✓ Store name: {store.name}")
    else:
        print(f"✗ Store not found: {store_id}")
        return False
    
    print("\n" + "="*80 + "\n")
    return True


def test_markdown_sanitization():
    """Test markdown sanitization with realistic email content"""
    print("="*80)
    print("Test 3: Markdown Sanitization")
    print("="*80)
    
    # Sample AI-generated content that might have markdown (from your screenshot)
    ai_content_with_issues = """**Subject:** Your Premium Snowboarding Experience Awaits – The Collection Snowboard: "Oxygen"

Thank you for choosing **yona-prod** for your winter sports needs. We are pleased to 
introduce you to one of our flagship offerings, **The Collection Snowboard: Oxygen**, 
a model engineered for performance, durability, and style on the slopes.

### Product Highlights
- **Precision-Engineered Core:** Optimized for stability and responsiveness at high speeds.
- **Advanced Camber Profile:** Delivers superior edge control and pop for aggressive carving.
- **Lightweight Yet Robust Construction:** Combines a carbon-reinforced laminate with premium basalt fibers.

### Pricing
- **Retail Price:** **$1,025.00** (USD)
- **Inclusive of:** Standard warranty, free shipping to all U.S. addresses

### Next Steps
If you are ready to place an order, you can do so directly through our secure checkout at 
[**yona-prod.com/oxygen**](https://yona-prod.com/oxygen). Should you require assistance 
with sizing, board setup, or financing options, our dedicated support team is available 24/7.

We appreciate the trust you place in **yona prod** and are confident that **The Collection 
Snowboard: Oxygen** will exceed your expectations on every run.

Warm  
Senior Product Specialist – Snowboarding Division  
yona-prod  
Phone: +1-800-555-0199 | Email: alex.rivera@yona-prod.com  
[www.yona-prod.com](https://www.yona-prod.com)"""
    
    print("Original content (showing first 200 chars):")
    print(ai_content_with_issues[:200] + "...")
    print("\n--- After Sanitization ---")
    
    # Sanitize the content
    sanitized = sanitize_email_content(ai_content_with_issues)
    print(sanitized[:600] + "..." if len(sanitized) > 600 else sanitized)
    
    # Verify sanitization
    print("\n--- Verification ---")
    checks = [
        ("**", "Bold markdown", False),
        ("###", "Header markdown", False),
        ("- **", "Bullet with bold", False),
        ("Subject:", "Subject line in body", False),
        # Note: "yona-prod" is the actual store name, not placeholder text
        ("](", "Markdown link syntax", False),
        ("Precision-Engineered Core", "Content preserved", True),
        ("$1,025.00", "Price preserved", True),
    ]

    all_passed = True
    for marker, description, should_exist in checks:
        exists = marker in sanitized
        if should_exist:
            if exists:
                print(f"✓ PASS: {description} preserved")
            else:
                print(f"✗ FAIL: {description} NOT preserved")
                all_passed = False
        else:
            if exists:
                print(f"✗ FAIL: {description} still present ({marker})")
                all_passed = False
            else:
                print(f"✓ PASS: {description} removed")

    # Note: yona-prod is the actual store name, so it should be preserved
    if "yona-prod" in sanitized:
        print("✓ PASS: Store name 'yona-prod' preserved (actual store name)")
    else:
        print("! NOTE: Store name 'yona-prod' not in content (may be expected)")

    if all_passed:
        print("\n✓ All sanitization checks passed!")
    else:
        print("\n✗ Some sanitization checks failed!")
    
    print("\n" + "="*80 + "\n")
    return all_passed


def test_template_content():
    """Test that email templates have proper HTML structure"""
    print("="*80)
    print("Test 4: Email Template Structure")
    print("="*80)
    
    service = TemplateTriggerService()
    
    # Get checkout abandonment template
    template = service._get_template_content('checkout_abandonment')
    
    print("Checking checkout_abandonment template...")
    
    # Verify HTML structure
    checks = [
        ("<!DOCTYPE html>", "DOCTYPE declaration"),
        ("<html>", "HTML tag"),
        ("<body", "Body tag"),
        ("{{first_name}}", "First name placeholder"),
        ("{{cart_items_html}}", "Cart items placeholder"),
        ("{{cart_value}}", "Cart value placeholder"),
        ("{{checkout_recovery_url}}", "Checkout URL placeholder"),
        ("background-color: #007bff", "Styled CTA button"),
    ]
    
    all_passed = True
    for expected, description in checks:
        if expected in template:
            print(f"✓ PASS: {description} found")
        else:
            print(f"✗ FAIL: {description} NOT found")
            all_passed = False
    
    # Check for things that should NOT be there
    bad_things = [
        ("Subject:", "Subject line in body"),
        ("**", "Bold markdown"),
        ("###", "Header markdown"),
    ]
    
    for bad, description in bad_things:
        if bad in template:
            print(f"✗ FAIL: {description} found (should be removed)")
            all_passed = False
        else:
            print(f"✓ PASS: {description} not present")
    
    print("\n" + "="*80 + "\n")
    return all_passed


def main():
    """Run all tests"""
    print("\n" + "="*80)
    print("CHECKOUT ABANDONMENT EMAIL GENERATION TEST")
    print("Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    print("="*80 + "\n")
    
    results = []
    
    try:
        # Test 1: Cart HTML Generation
        results.append(("Cart HTML Generation", test_cart_html_generation()))
        
        # Test 2: Store Data Retrieval
        results.append(("Store Data Retrieval", test_store_data()))
        
        # Test 3: Markdown Sanitization
        results.append(("Markdown Sanitization", test_markdown_sanitization()))
        
        # Test 4: Template Structure
        results.append(("Template Structure", test_template_content()))
        
    except Exception as e:
        print(f"\n✗ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
    
    # Summary
    print("="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    for test_name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"{status}: {test_name}")
    
    all_passed = all(passed for _, passed in results)
    
    if all_passed:
        print("\n✓ ALL TESTS PASSED!")
    else:
        print("\n✗ SOME TESTS FAILED!")
    
    print("="*80)


if __name__ == "__main__":
    main()
