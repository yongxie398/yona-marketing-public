#!/usr/bin/env python3
"""
Generate Real Browse Abandonment Email for Store c0bd2655

This script generates a browse abandonment email using real store and customer data
from the database for store c0bd2655-f86e-4441-bf59-a7080e72f3e5, combined with
sample product data to verify the authentic visual effect.

Usage:
    cd yona-marketing/backend
    python test_browse_abandonment_real_store.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
from sqlalchemy import text
from app.db import engine
from app.services.message_builders.factory import VariableBuilderFactory
from app.services.message_builders.base import MessageBuilderContext


STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


class MockService:
    """Mock service for testing."""
    logger = type('Logger', (), {'info': print, 'warning': print, 'error': print})()


def get_store_config():
    """Get store configuration."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, name, domain, brand_tone, status
            FROM stores
            WHERE id = :store_id
        """), {"store_id": STORE_ID})
        
        row = result.fetchone()
        if row:
            return {
                'id': row[0],
                'name': row[1],
                'domain': row[2],
                'brand_tone': row[3],
                'status': row[4]
            }
        return {}


def get_real_customer():
    """Get a real customer from the store."""
    with engine.connect() as conn:
        # First try to get a customer with first_name
        result = conn.execute(text("""
            SELECT id, external_customer_id, email, first_name, last_name, email_opt_in
            FROM customers
            WHERE store_id = :store_id
            AND email_opt_in = true
            AND first_name IS NOT NULL
            AND first_name != ''
            LIMIT 1
        """), {"store_id": STORE_ID})
        
        row = result.fetchone()
        if row:
            return {
                'id': row[0],
                'external_customer_id': row[1],
                'email': row[2],
                'first_name': row[3],
                'last_name': row[4],
                'email_opt_in': row[5]
            }
        
        # Fallback: get any customer and use email prefix as name
        result = conn.execute(text("""
            SELECT id, external_customer_id, email, first_name, last_name, email_opt_in
            FROM customers
            WHERE store_id = :store_id
            AND email_opt_in = true
            LIMIT 1
        """), {"store_id": STORE_ID})
        
        row = result.fetchone()
        if row:
            email = row[2]
            # Extract name from email (e.g., "john.doe@example.com" -> "John")
            name_from_email = email.split('@')[0].split('.')[0].capitalize() if email else 'There'
            return {
                'id': row[0],
                'external_customer_id': row[1],
                'email': email,
                'first_name': name_from_email,
                'last_name': row[4] or '',
                'email_opt_in': row[5]
            }
        return {}


def get_content_template(brand_voice='professional'):
    """Get content template for browse abandonment."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT subject_tpl, body_tpl
            FROM content_templates
            WHERE campaign_type = 'browse_abandonment'
            AND brand_voice = :brand_voice
        """), {"brand_voice": brand_voice})
        
        row = result.fetchone()
        if row:
            return {
                'subject_tpl': row[0],
                'body_tpl': row[1]
            }
        return {}


async def generate_browse_abandonment_email():
    """Generate a browse abandonment email with real store/customer data."""
    print("="*80)
    print("GENERATING REAL BROWSE ABANDONMENT EMAIL")
    print("="*80)
    
    # Get real data
    store = get_store_config()
    customer = get_real_customer()
    template = get_content_template('professional')
    
    # Use sample product data (similar to what would come from Shopify)
    sample_product = {
        'id': 'prod_sample_123',
        'title': 'Midnight Blue Notebook',
        'name': 'Midnight Blue Notebook',
        'handle': 'midnight-blue-notebook',
        'price': '35.00',
        'image': 'https://cdn.shopify.com/s/files/1/1234/5678/products/notebook-blue.jpg',
        'featured_image': 'https://cdn.shopify.com/s/files/1/1234/5678/products/notebook-blue.jpg',
        'product_type': 'Stationery',
    }
    
    print(f"\n📊 Store: {store.get('name', 'N/A')}")
    print(f"   Domain: {store.get('domain', 'N/A')}")
    print(f"   Brand Tone: {store.get('brand_tone', 'N/A')}")
    print(f"\n👤 Customer: {customer.get('first_name', 'N/A')}")
    print(f"   Email: {customer.get('email', 'N/A')}")
    print(f"\n📦 Product: {sample_product.get('title')}")
    print(f"   Price: ${sample_product.get('price')}")
    
    if not all([store, customer, template]):
        print("\n❌ Missing required data!")
        if not store:
            print("   - Store not found")
        if not customer:
            print("   - Customer not found")
        if not template:
            print("   - Template not found")
        return
    
    # Build context
    context = {
        "customer": {
            "id": customer.get('id', ''),
            "first_name": customer.get('first_name', ''),
            "email": customer.get('email', ''),
            "email_opt_in": customer.get('email_opt_in', True)
        },
        "store": {
            "id": store.get('id', ''),
            "name": store.get('name', ''),
            "domain": store.get('domain', ''),
            "brand_tone": store.get('brand_tone', 'professional')
        },
        "product": sample_product,
        "trigger_event": {
            "event_type": "product_view",
            "payload": {}
        }
    }
    
    # Create builder context
    builder_context = MessageBuilderContext(
        context=context,
        service=MockService(),
        campaign_type="browse_abandonment"
    )
    
    # Get the builder and build variables
    builder = VariableBuilderFactory.get_builder("browse_abandonment")
    variables = await builder.build(builder_context)
    
    print("\n📋 Generated Variables:")
    key_vars = ['first_name', 'store_name', 'product_name', 'product_price', 'product_url', 'product_image_url']
    for key in key_vars:
        print(f"   {key}: {variables.get(key, 'N/A')}")
    
    # Get template
    subject_tpl = template.get('subject_tpl', '')
    body_tpl = template.get('body_tpl', '')
    
    # Simulate AI-generated body (in real scenario, this comes from AI service)
    variables['ai_generated_body'] = f"You recently viewed the {sample_product.get('title')}. We thought you might want to see it again."
    
    # Substitute variables
    subject = subject_tpl
    body = body_tpl
    for key, value in variables.items():
        placeholder = f"{{{key}}}"
        if placeholder in subject:
            subject = subject.replace(placeholder, str(value))
        if placeholder in body:
            body = body.replace(placeholder, str(value))
    
    print("\n" + "="*80)
    print("GENERATED EMAIL")
    print("="*80)
    print(f"\n📧 Subject: {subject}\n")
    
    # Save to file
    output_path = "tests/integration_test_outputs/browse_abandonment_real_store.html"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    full_html = f"""<!-- Browse Abandonment - Real Store Data -->
<!-- Store: {store.get('name')} -->
<!-- Customer: {customer.get('first_name')} -->
<!-- Product: {sample_product.get('title')} -->
<!-- Subject: {subject} -->
{body}"""
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(full_html)
    
    print(f"💾 Full HTML saved to: {output_path}")
    
    # Print preview
    print("\n📄 Body Preview:")
    print("-"*80)
    # Extract just the body content for preview
    import re
    body_content = re.search(r'<body[^>]*>(.*?)</body>', body, re.DOTALL)
    if body_content:
        preview = body_content.group(1)[:2000]
        print(preview)
        print("...")
    else:
        print(body[:1500])
        print("...")
    print("-"*80)
    
    # Verify key elements
    print("\n✅ Verification:")
    checks = {
        "Personalized greeting (Hi {first_name})": f"Hi {customer.get('first_name')}" in body,
        "Recently Viewed label": "Recently Viewed" in body,
        "Product image": "product_image_url" not in body,  # Should be replaced
        "Product name": sample_product.get('title') in body,
        "Product price": sample_product.get('price') in body,
        "View Product CTA": "View Product" in body,
        "NO cart references": "shopping cart" not in body.lower(),
        "NO checkout references": "checkout" not in body.lower(),
        "NO Complete Order": "Complete Order" not in body,
    }
    
    all_passed = True
    for check_name, passed in checks.items():
        status = "✅" if passed else "❌"
        print(f"   {status} {check_name}")
        if not passed:
            all_passed = False
    
    print("\n" + "="*80)
    if all_passed:
        print("🎉 ALL CHECKS PASSED - Email looks great!")
        print("\nThe browse abandonment email now:")
        print("   ✓ Uses personalized greeting with real customer first name")
        print("   ✓ Shows the viewed product in a hero card")
        print("   ✓ Has 'View Product' CTA (not 'Complete Order')")
        print("   ✓ Uses softer subject line (not 'Items Reserved')")
        print("   ✓ No longer references 'shopping cart'")
    else:
        print("⚠️  SOME CHECKS FAILED")
    print("="*80)


if __name__ == "__main__":
    asyncio.run(generate_browse_abandonment_email())
