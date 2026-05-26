"""
Debug template lookup
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

async def debug_template():
    from app.services.enhanced_ai_agent import enhanced_ai_agent_service
    
    # Test template lookup
    template = await enhanced_ai_agent_service._get_content_template("checkout_abandonment", "professional")
    print(f"Template found: {template is not None}")
    if template:
        print(f"Subject template: {template.get('subject_tpl')}")
        print(f"Body template length: {len(template.get('body_tpl', ''))}")
    
    # Test with variables
    variables = {
        "store_name": "Yona Test Store",
        "brand_tone": "professional",
        "first_name": "Test",
        "customer_name": "Test Customer"
    }
    
    # Test _fill_template
    if template and template.get('subject_tpl'):
        subject = enhanced_ai_agent_service._fill_template(template['subject_tpl'], variables)
        print(f"Filled subject: {subject}")
    else:
        print("No subject template found!")

if __name__ == "__main__":
    asyncio.run(debug_template())
