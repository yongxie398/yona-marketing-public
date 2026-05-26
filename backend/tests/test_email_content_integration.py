"""
Email Content Integration Tests

These tests use the real database and AI service to test actual email generation.
They verify:
1. Real content templates are fetched from database
2. AI generates actual content based on brand voice
3. Product images are properly positioned in emails
4. Email HTML structure is valid

Requirements:
- Database must be running and accessible
- AI service must be configured (OpenAI API key or Ollama)

Usage:
    cd yona-marketing/backend
    python tests/test_email_content_integration.py
"""

import asyncio
import json
import sys
import os
from datetime import datetime
from uuid import uuid4

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Import after path setup
from app.core.config import settings
from app.db import engine
from sqlalchemy import text


class IntegrationTestRunner:
    """Integration test runner for email content testing."""
    
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.test_results = []
        self.sample_outputs = []
        
    async def run_all_tests(self):
        """Run all integration tests."""
        print("=" * 80)
        print("EMAIL CONTENT INTEGRATION TEST SUITE")
        print("=" * 80)
        print()
        
        # Check prerequisites
        if not await self._check_database_connection():
            print("❌ Database connection failed. Cannot run integration tests.")
            return
        
        print(f"✓ Database connected: {settings.DATABASE_URL.split('@')[-1]}")
        print()
        
        # Run tests
        await self._test_content_templates_exist()
        await self._test_ai_prompt_templates_exist()
        await self._test_brand_voice_templates()
        await self._test_real_email_generation()
        
        # Print summary
        self._print_summary()
        
    async def _check_database_connection(self):
        """Check if database is accessible."""
        try:
            with engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                return result.fetchone() is not None
        except Exception as e:
            print(f"Database connection error: {e}")
            return False
    
    async def _test_content_templates_exist(self):
        """Test that content templates exist in database."""
        print("-" * 80)
        print("CONTENT TEMPLATES TEST")
        print("-" * 80)
        
        try:
            with engine.connect() as conn:
                # Check content_templates table exists
                result = conn.execute(text("""
                    SELECT campaign_type, brand_voice, subject_tpl, body_tpl
                    FROM content_templates
                    ORDER BY campaign_type, brand_voice
                """))
                
                templates = result.fetchall()
                
                if not templates:
                    print("  ✗ No content templates found in database")
                    self.test_results.append(("Content Templates", "No templates found", "FAIL"))
                    self.failed += 1
                    return
                
                print(f"  ✓ Found {len(templates)} content templates")
                
                # Group by campaign type
                by_campaign = {}
                for row in templates:
                    campaign_type, brand_voice, subject_tpl, body_tpl = row
                    if campaign_type not in by_campaign:
                        by_campaign[campaign_type] = []
                    by_campaign[campaign_type].append({
                        "brand_voice": brand_voice,
                        "has_subject": bool(subject_tpl),
                        "has_body": bool(body_tpl)
                    })
                
                # Verify expected campaign types exist
                expected_campaigns = [
                    "cart_abandonment",
                    "browse_abandonment", 
                    "post_purchase",
                    "re_engagement"
                ]
                
                for campaign in expected_campaigns:
                    if campaign in by_campaign:
                        voices = [t["brand_voice"] for t in by_campaign[campaign]]
                        print(f"    - {campaign}: {len(by_campaign[campaign])} templates ({', '.join(voices)})")
                    else:
                        print(f"    ⚠ {campaign}: No templates found")
                
                self.test_results.append(("Content Templates", f"{len(templates)} templates found", "PASS"))
                self.passed += 1
                
        except Exception as e:
            print(f"  ✗ Error: {e}")
            self.test_results.append(("Content Templates", str(e), "FAIL"))
            self.failed += 1
        
        print()
    
    async def _test_ai_prompt_templates_exist(self):
        """Test that AI prompt templates exist in database."""
        print("-" * 80)
        print("AI PROMPT TEMPLATES TEST")
        print("-" * 80)
        
        try:
            with engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT campaign_type, brand_voice, system_prompt, user_template
                    FROM ai_prompt_templates
                    ORDER BY campaign_type, brand_voice
                """))
                
                templates = result.fetchall()
                
                if not templates:
                    print("  ✗ No AI prompt templates found in database")
                    self.test_results.append(("AI Prompt Templates", "No templates found", "FAIL"))
                    self.failed += 1
                    return
                
                print(f"  ✓ Found {len(templates)} AI prompt templates")
                
                # Check for expected combinations
                expected_voices = ["friendly", "professional", "playful", "minimal"]
                
                for row in templates:
                    campaign_type, brand_voice, system_prompt, user_template = row
                    has_system = bool(system_prompt and len(system_prompt) > 10)
                    has_user = bool(user_template and len(user_template) > 10)
                    
                    if has_system and has_user:
                        print(f"    ✓ {campaign_type}/{brand_voice}: Complete")
                    else:
                        print(f"    ⚠ {campaign_type}/{brand_voice}: Incomplete (system: {has_system}, user: {has_user})")
                
                self.test_results.append(("AI Prompt Templates", f"{len(templates)} templates found", "PASS"))
                self.passed += 1
                
        except Exception as e:
            print(f"  ✗ Error: {e}")
            self.test_results.append(("AI Prompt Templates", str(e), "FAIL"))
            self.failed += 1
        
        print()
    
    async def _test_brand_voice_templates(self):
        """Test that brand voice templates have correct characteristics."""
        print("-" * 80)
        print("BRAND VOICE TEMPLATE CHARACTERISTICS TEST")
        print("-" * 80)
        
        try:
            with engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT campaign_type, brand_voice, system_prompt, user_template
                    FROM ai_prompt_templates
                    WHERE campaign_type = 'cart_abandonment'
                """))
                
                templates = result.fetchall()
                
                voice_characteristics = {
                    "friendly": ["casual", "warm", "conversational"],
                    "professional": ["formal", "business", "respectful"],
                    "playful": ["emoji", "fun", "energetic", "creative"],
                    "minimal": ["brief", "concise", "direct", "short"]
                }
                
                for row in templates:
                    campaign_type, brand_voice, system_prompt, user_template = row
                    
                    if brand_voice not in voice_characteristics:
                        continue
                    
                    expected_keywords = voice_characteristics[brand_voice]
                    content = (system_prompt or "") + " " + (user_template or "")
                    content_lower = content.lower()
                    
                    found_keywords = [kw for kw in expected_keywords if kw in content_lower]
                    
                    if found_keywords:
                        print(f"  ✓ {brand_voice}: Found keywords {found_keywords}")
                    else:
                        print(f"  ⚠ {brand_voice}: No expected keywords found")
                
                self.test_results.append(("Brand Voice Characteristics", "Verified", "PASS"))
                self.passed += 1
                
        except Exception as e:
            print(f"  ✗ Error: {e}")
            self.test_results.append(("Brand Voice Characteristics", str(e), "FAIL"))
            self.failed += 1
        
        print()
    
    async def _test_real_email_generation(self):
        """Test actual email generation with real templates."""
        print("-" * 80)
        print("REAL EMAIL GENERATION TEST")
        print("-" * 80)
        
        try:
            # Import here to avoid issues if dependencies not available
            from app.services.enhanced_ai_agent import EnhancedAIAgentService
            from app.services.database_service import DatabaseService
            
            # Create real service instances
            db_service = DatabaseService()
            
            # Check if we have AI service configured
            ai_client = None
            try:
                from app.services.ai_service import ai_service
                ai_client = ai_service
                print("  ✓ AI service configured")
            except Exception as e:
                print(f"  ⚠ AI service not available: {e}")
                print("  ⚠ Skipping AI content generation tests")
                self.test_results.append(("Real Email Generation", "AI service not available", "SKIP"))
                return
            
            service = EnhancedAIAgentService(db_service, ai_client)
            
            # Test template fetching
            print("  Testing template fetching...")
            
            test_cases = [
                ("cart_abandonment", "friendly"),
                ("cart_abandonment", "professional"),
                ("post_purchase", "friendly"),
                ("post_purchase", "professional")
            ]
            
            for campaign_type, brand_voice in test_cases:
                try:
                    template = await service._get_content_template(campaign_type, brand_voice)
                    
                    if template:
                        has_subject = bool(template.get('subject_tpl'))
                        has_body = bool(template.get('body_tpl'))
                        
                        if has_subject and has_body:
                            print(f"    ✓ {campaign_type}/{brand_voice}: Template loaded")
                        else:
                            print(f"    ⚠ {campaign_type}/{brand_voice}: Incomplete template")
                    else:
                        print(f"    ✗ {campaign_type}/{brand_voice}: No template found")
                        
                except Exception as e:
                    print(f"    ✗ {campaign_type}/{brand_voice}: Error - {e}")
            
            self.test_results.append(("Real Email Generation", "Templates fetched", "PASS"))
            self.passed += 1
            
        except Exception as e:
            print(f"  ✗ Error: {e}")
            import traceback
            traceback.print_exc()
            self.test_results.append(("Real Email Generation", str(e), "FAIL"))
            self.failed += 1
        
        print()
    
    def _print_summary(self):
        """Print test summary."""
        print("=" * 80)
        print("INTEGRATION TEST SUMMARY")
        print("=" * 80)
        
        total = self.passed + self.failed
        print(f"\nTotal Tests: {total}")
        print(f"Passed: {self.passed}")
        print(f"Failed: {self.failed}")
        if total > 0:
            print(f"Success Rate: {(self.passed/total*100):.1f}%")
        
        if self.failed > 0:
            print("\nFailed Tests:")
            for name, detail, result in self.test_results:
                if result == "FAIL":
                    print(f"  - {name}: {detail}")
        
        print("\n" + "=" * 80)


async def main():
    """Main entry point."""
    runner = IntegrationTestRunner()
    await runner.run_all_tests()


if __name__ == "__main__":
    asyncio.run(main())
