"""
DEPRECATED: Test Post-Purchase Email with Specific Store

This test file is deprecated because post_purchase_email_service.py has been removed.
The post-purchase campaign now uses the unified flow through enhanced_ai_agent.

Please use the unified flow tests instead:
- tests/manual_test_email.py (updated for unified flow)

Migration Guide:
- Old: from app.services.post_purchase_email_service import post_purchase_email_service
- New: Use enhanced_ai_agent_service._generate_message_content()

The unified flow uses:
1. content_templates table for HTML structure
2. ai_prompt_templates table for AI content
3. PostPurchaseVariableBuilder for variable generation
4. ai_generator.py for template filling
"""

print("=" * 60)
print("DEPRECATED TEST FILE")
print("=" * 60)
print("""
This test file is deprecated because post_purchase_email_service.py has been removed.

The post-purchase campaign now uses the unified flow:
- enhanced_ai_agent_service._generate_message_content()
- Uses content_templates and ai_prompt_templates from database
- Uses PostPurchaseVariableBuilder for variable generation

Please use tests/manual_test_email.py instead.
""")
print("=" * 60)

# Exit without running tests
import sys
sys.exit(0)

# Original test content preserved below (not executed)
"""
# Original imports and code preserved for reference:
# from app.services.post_purchase_email_service import post_purchase_email_service
# ...
"""
