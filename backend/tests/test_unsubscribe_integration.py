#!/usr/bin/env python3
"""
Test: Verify unsubscribe integration in campaign email flow

This test verifies:
1. All content_templates have both {unsubscribe_url} and {preferences_url}
2. The unsubscribe service properly generates URLs
3. The content_templates in the database render with valid unsubscribe URLs
4. Transactional emails (refund) don't have unsubscribe links
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from sqlalchemy import text
from app.db import engine
from app.services.unsubscribe_service import get_unsubscribe_service


def test_content_templates_have_unsubscribe_links():
    """Test that all marketing email templates have unsubscribe and preferences links."""
    print("\n🧪 Test 1: Content Templates Unsubscribe Links")
    print("-" * 60)

    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT campaign_type, brand_voice, body_tpl
                FROM content_templates
                WHERE campaign_type IN (
                    'cart_abandonment',
                    'browse_abandonment',
                    'checkout_abandonment',
                    'post_purchase',
                    're_engagement'
                )
                ORDER BY campaign_type, brand_voice
            """))

            templates = result.fetchall()
            all_passed = True
            errors = []

            for template in templates:
                campaign_type, brand_voice, body_tpl = template
                has_unsubscribe = '{unsubscribe_url}' in body_tpl
                has_preferences = '{preferences_url}' in body_tpl

                if not has_unsubscribe:
                    all_passed = False
                    errors.append(f"❌ {campaign_type} - {brand_voice}: Missing {{unsubscribe_url}}")
                elif not has_preferences:
                    all_passed = False
                    errors.append(f"❌ {campaign_type} - {brand_voice}: Missing {{preferences_url}}")
                else:
                    print(f"✅ {campaign_type:<25} {brand_voice:<15} - Both links present")

            if errors:
                print("\nErrors found:")
                for error in errors:
                    print(f"  {error}")
                return False
            else:
                print(f"\n✅ All {len(templates)} templates have both unsubscribe and preferences links!")
                return True

    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False


def test_unsubscribe_service_generates_urls():
    """Test that the unsubscribe service properly generates URLs."""
    print("\n🧪 Test 2: Unsubscribe Service URL Generation")
    print("-" * 60)

    try:
        service = get_unsubscribe_service()
        customer_id = "test-customer-123"
        store_id = "test-store-456"
        base_url = "https://app.yonamark.com"

        # Test unsubscribe URL generation
        unsubscribe_url = service.generate_unsubscribe_url(customer_id, store_id, base_url)
        print(f"✅ Unsubscribe URL generated: {unsubscribe_url[:60]}...")

        # Verify URL format
        assert base_url in unsubscribe_url, "Base URL not in unsubscribe URL"
        assert '/unsubscribe' in unsubscribe_url, "Unsubscribe path not in URL"
        assert 'token=' in unsubscribe_url, "Token parameter not in URL"

        # Test preferences URL generation
        preferences_url = service.generate_preferences_url(customer_id, store_id, base_url)
        print(f"✅ Preferences URL generated: {preferences_url[:60]}...")

        # Verify URL format
        assert base_url in preferences_url, "Base URL not in preferences URL"
        assert '/settings/email' in preferences_url, "Settings path not in URL"
        assert 'token=' in preferences_url, "Token parameter not in URL"

        print("✅ Unsubscribe service generates valid URLs!")
        return True

    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False


async def test_content_templates_render_unsubscribe_urls():
    """Test that content_templates render with valid unsubscribe URLs when filled."""
    print("\n🧪 Test 3: Content Templates Render Unsubscribe URLs")
    print("-" * 60)

    try:
        from app.services.enhanced_ai_agent import enhanced_ai_agent_service

        unsubscribe_url = "https://app.yonamark.com/unsubscribe?token=test-token-abc"
        preferences_url = "https://app.yonamark.com/settings/email?token=test-token-abc"

        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT campaign_type, brand_voice, body_tpl
                FROM content_templates
                WHERE campaign_type IN (
                    'cart_abandonment',
                    'browse_abandonment',
                    'checkout_abandonment',
                    'post_purchase',
                    're_engagement'
                )
                ORDER BY campaign_type, brand_voice
                LIMIT 5
            """))

            templates = result.fetchall()
            all_passed = True

            for template in templates:
                campaign_type, brand_voice, body_tpl = template
                variables = {
                    "unsubscribe_url": unsubscribe_url,
                    "preferences_url": preferences_url,
                }
                rendered = enhanced_ai_agent_service._fill_template(body_tpl, variables)

                has_unsubscribe = unsubscribe_url in rendered
                has_preferences = preferences_url in rendered

                if not has_unsubscribe:
                    all_passed = False
                    print(f"❌ {campaign_type} - {brand_voice}: Unsubscribe URL not rendered")
                elif not has_preferences:
                    all_passed = False
                    print(f"❌ {campaign_type} - {brand_voice}: Preferences URL not rendered")
                else:
                    print(f"✅ {campaign_type:<25} {brand_voice:<15} - URLs rendered correctly")

        if all_passed:
            print("✅ Content templates render unsubscribe URLs correctly!")
        return all_passed

    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_transactional_emails_not_modified():
    """Test that transactional emails (refund emails) don't have unsubscribe links."""
    print("\n🧪 Test 4: Transactional Emails Not Modified")
    print("-" * 60)

    try:
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT campaign_type, brand_voice, body_tpl
                FROM content_templates
                WHERE campaign_type IN ('refund_confirmation', 'refund_rejection')
            """))

            templates = result.fetchall()

            for template in templates:
                campaign_type, brand_voice, body_tpl = template
                has_unsubscribe = '{unsubscribe_url}' in body_tpl
                has_preferences = '{preferences_url}' in body_tpl

                if has_unsubscribe or has_preferences:
                    print(f"❌ {campaign_type} should NOT have unsubscribe links (transactional)")
                    return False
                else:
                    print(f"✅ {campaign_type} - No unsubscribe links (correct for transactional)")

        print("✅ Transactional emails correctly don't have unsubscribe links!")
        return True

    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False


async def run_all_tests():
    """Run all tests and report results."""
    print("\n" + "=" * 60)
    print("🚀 Running Unsubscribe Integration Tests")
    print("=" * 60)

    results = []

    # Test 1: Content templates
    results.append(("Content Templates", test_content_templates_have_unsubscribe_links()))

    # Test 2: Unsubscribe service
    results.append(("Unsubscribe Service", test_unsubscribe_service_generates_urls()))

    # Test 3: Content templates render unsubscribe URLs
    results.append(("Content Template Render", await test_content_templates_render_unsubscribe_urls()))

    # Test 4: Transactional emails
    results.append(("Transactional Emails", test_transactional_emails_not_modified()))

    # Summary
    print("\n" + "=" * 60)
    print("📊 Test Results Summary")
    print("=" * 60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name:<30} {status}")

    print("-" * 60)
    print(f"Total: {passed}/{total} tests passed")

    if passed == total:
        print("\n🎉 All tests passed! Unsubscribe integration is working correctly.")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Please review the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(run_all_tests())
    sys.exit(exit_code)
