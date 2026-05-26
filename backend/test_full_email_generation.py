#!/usr/bin/env python3
"""
Test script to verify full email generation with brand_tone.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID

async def test_full_email_generation():
    from app.services.database_service import db_service
    from app.services.context_assembler import ContextAssembler
    from app.services.message_builders import BrowseAbandonmentVariableBuilder, MessageBuilderContext, AIContentGenerator
    from app.services.enhanced_ai_agent import enhanced_ai_agent_service
    
    # Test store ID from the user's query
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    # Build store context
    assembler = ContextAssembler(db_service)
    store_context = await assembler._build_store_context(store_id)
    print(f"Store context brand_tone: {store_context.get('brand_tone')}")
    
    # Simulate the full context
    full_context = {
        "customer": {"first_name": "Steven", "id": "test-customer-id", "email": "steven@example.com"},
        "store": store_context,
        "product": {"title": "The Collection Snowboard: Hydrogen", "price": "600.00", "handle": "snowboard-hydrogen"},
        "trigger_event": {"payload": {}},
        "cart": {"line_items": [{"title": "The Collection Snowboard: Hydrogen", "price": "600.00", "quantity": 1}], "total_price": 600.00, "currency": "USD"}
    }
    
    # Test the variable builder
    builder = BrowseAbandonmentVariableBuilder()
    builder_context = MessageBuilderContext(
        context=full_context,
        service=None,
        campaign_type="browse_abandonment"
    )
    
    variables = await builder.build(builder_context)
    print(f"\nVariables from builder:")
    print(f"  brand_tone: {variables.get('brand_tone')}")
    print(f"  greeting_line: {variables.get('greeting_line')}")
    print(f"  first_name: {variables.get('first_name')}")
    
    # Test getting content template
    brand_tone = variables.get("brand_tone", "friendly")
    print(f"\nFetching template for browse_abandonment / {brand_tone}")
    template = await enhanced_ai_agent_service._get_content_template("browse_abandonment", brand_tone)
    if template:
        print(f"  Template found: ID={template.get('id')}")
        print(f"  Subject template: {template.get('subject_tpl', 'N/A')}")
        print(f"  Body template (first 150 chars): {template.get('body_tpl', 'N/A')[:150]}...")
    else:
        print("  No template found!")
    
    # Test AI content generation (without actual AI call)
    print("\nTesting AI generator fallback (no AI client):")
    ai_generator = AIContentGenerator(ai_client=None)
    fallback_result = await ai_generator._generate_fallback("browse_abandonment", variables)
    print(f"  Fallback success: {fallback_result.get('success')}")
    print(f"  Subject: {fallback_result.get('email', {}).get('subject', 'N/A')}")
    print(f"  Body (first 300 chars): {fallback_result.get('email', {}).get('body', 'N/A')[:300]}...")

if __name__ == "__main__":
    asyncio.run(test_full_email_generation())
