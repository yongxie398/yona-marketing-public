#!/usr/bin/env python3
"""Test Post-Purchase Campaign Metrics Fix - Local DB (No Mocks)

This test verifies that the fix for post-purchase campaign metrics works correctly
by testing against the actual local development database.

Tests:
1. Direct increment of ai_messages_sent via MetricsAggregationService
2. Direct increment of messages_sent via MetricsAggregationService  
3. send_email() with is_ai_generated=True updates ai_messages_sent
4. send_email() with is_ai_generated=False updates messages_sent
5. record_ai_message() updates ai_messages_sent in both tables
"""

import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from datetime import date, datetime
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.metrics_aggregation_service import MetricsAggregationService
from app.services.messaging_service import MessagingService
from app.services.cost_control_service import CostControlService

# Test Configuration
TEST_STORE_ID = UUID("c0bd2655-f86e-4441-bf59-a7080e72f3e5")
TEST_DATE = date.today()

# Colors for output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"


def print_header(title):
    """Print a formatted header"""
    print("\n" + "=" * 70)
    print(f" {title}")
    print("=" * 70)


def print_result(test_name, passed, details=""):
    """Print test result"""
    status = f"{GREEN}✓ PASS{RESET}" if passed else f"{RED}✗ FAIL{RESET}"
    print(f"  {status} - {test_name}")
    if details:
        print(f"         {details}")


def get_current_metrics(store_id: UUID, target_date: date) -> dict:
    """Get current metrics from store_metrics_daily"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT messages_sent, ai_messages_sent, emails_sent,
                       revenue_attributed, billable_revenue, calculated_fee
                FROM store_metrics_daily
                WHERE store_id = :store_id AND date = :date
            """),
            {"store_id": str(store_id), "date": target_date}
        )
        row = result.fetchone()
        if row:
            return {
                "messages_sent": row[0] or 0,
                "ai_messages_sent": row[1] or 0,
                "emails_sent": row[2] or 0,
                "revenue_attributed": float(row[3]) if row[3] else 0.0,
                "billable_revenue": float(row[4]) if row[4] else 0.0,
                "calculated_fee": float(row[5]) if row[5] else 0.0,
            }
        return {
            "messages_sent": 0,
            "ai_messages_sent": 0,
            "emails_sent": 0,
            "revenue_attributed": 0.0,
            "billable_revenue": 0.0,
            "calculated_fee": 0.0,
        }


def get_billing_summary_metrics(store_id: UUID) -> dict:
    """Get current metrics from store_billing_summaries"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT ai_messages_sent, emails_sent, ai_cost_incurred
                FROM store_billing_summaries
                WHERE store_id = :store_id
                AND billing_period_start <= CURRENT_DATE
                AND billing_period_end >= CURRENT_DATE
            """),
            {"store_id": str(store_id)}
        )
        row = result.fetchone()
        if row:
            return {
                "ai_messages_sent": row[0] or 0,
                "emails_sent": row[1] or 0,
                "ai_cost_incurred": float(row[2]) if row[2] else 0.0,
            }
        return {
            "ai_messages_sent": 0,
            "emails_sent": 0,
            "ai_cost_incurred": 0.0,
        }


async def test_direct_increment_ai_messages():
    """Test 1: Direct increment of ai_messages_sent via MetricsAggregationService"""
    print_header("TEST 1: Direct Increment - ai_messages_sent")
    
    # Get initial metrics
    initial = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  Initial ai_messages_sent: {initial['ai_messages_sent']}")
    
    # Increment ai_messages_sent
    await MetricsAggregationService.increment_message_count(
        store_id=TEST_STORE_ID,
        target_date=TEST_DATE,
        message_type="ai"
    )
    
    # Get updated metrics
    updated = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  Updated ai_messages_sent: {updated['ai_messages_sent']}")
    
    # Verify
    expected = initial['ai_messages_sent'] + 1
    passed = updated['ai_messages_sent'] == expected
    print_result(
        "Direct increment ai_messages_sent",
        passed,
        f"Expected: {expected}, Got: {updated['ai_messages_sent']}"
    )
    
    return passed


async def test_direct_increment_messages():
    """Test 2: Direct increment of messages_sent via MetricsAggregationService"""
    print_header("TEST 2: Direct Increment - messages_sent")
    
    # Get initial metrics
    initial = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  Initial messages_sent: {initial['messages_sent']}")
    
    # Increment messages_sent (using "message" type which maps to messages_sent)
    await MetricsAggregationService.increment_message_count(
        store_id=TEST_STORE_ID,
        target_date=TEST_DATE,
        message_type="message"
    )
    
    # Get updated metrics
    updated = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  Updated messages_sent: {updated['messages_sent']}")
    
    # Verify
    expected = initial['messages_sent'] + 1
    passed = updated['messages_sent'] == expected
    print_result(
        "Direct increment messages_sent",
        passed,
        f"Expected: {expected}, Got: {updated['messages_sent']}"
    )
    
    return passed


async def test_send_email_with_ai_generated():
    """Test 3: send_email() with is_ai_generated=True updates ai_messages_sent"""
    print_header("TEST 3: send_email() with is_ai_generated=True")
    
    # Get initial metrics
    initial = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  Initial ai_messages_sent: {initial['ai_messages_sent']}")
    
    # Create messaging service
    messaging_service = MessagingService()
    
    # Send email with AI generated flag
    message_data = {
        "tenant_id": 1,
        "to_email": "test@example.com",
        "subject": "Test AI Email",
        "content": "<p>This is a test AI-generated email</p>",
        "store_id": str(TEST_STORE_ID),
        "customer_id": str(TEST_STORE_ID),  # Using store_id as customer_id for test
    }
    
    try:
        result = await messaging_service.send_email(message_data, is_ai_generated=True)
        print(f"  Email send result: {result['status']}")
        
        # Get updated metrics
        updated = get_current_metrics(TEST_STORE_ID, TEST_DATE)
        print(f"  Updated ai_messages_sent: {updated['ai_messages_sent']}")
        
        # Verify (if email was sent successfully)
        if result['status'] == 'success':
            expected = initial['ai_messages_sent'] + 1
            passed = updated['ai_messages_sent'] == expected
            print_result(
                "send_email() with is_ai_generated=True",
                passed,
                f"Expected: {expected}, Got: {updated['ai_messages_sent']}"
            )
        else:
            print(f"  {YELLOW}⚠ WARNING{RESET} - Email send failed (may be expected in test env)")
            print(f"         Provider response: {result.get('provider_response', 'N/A')}")
            # Still check if metrics were updated (they should be regardless of email provider)
            passed = updated['ai_messages_sent'] > initial['ai_messages_sent']
            print_result(
                "Metrics updated despite email failure",
                passed,
                f"Initial: {initial['ai_messages_sent']}, Updated: {updated['ai_messages_sent']}"
            )
        
        return passed
        
    except Exception as e:
        print(f"  {RED}✗ ERROR{RESET} - Exception during test: {e}")
        return False


async def test_send_email_without_ai_generated():
    """Test 4: send_email() with is_ai_generated=False updates messages_sent"""
    print_header("TEST 4: send_email() with is_ai_generated=False")
    
    # Get initial metrics
    initial = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  Initial messages_sent: {initial['messages_sent']}")
    
    # Create messaging service
    messaging_service = MessagingService()
    
    # Send email without AI generated flag
    message_data = {
        "tenant_id": 1,
        "to_email": "test@example.com",
        "subject": "Test Regular Email",
        "content": "<p>This is a test regular email</p>",
        "store_id": str(TEST_STORE_ID),
        "customer_id": str(TEST_STORE_ID),
    }
    
    try:
        result = await messaging_service.send_email(message_data, is_ai_generated=False)
        print(f"  Email send result: {result['status']}")
        
        # Get updated metrics
        updated = get_current_metrics(TEST_STORE_ID, TEST_DATE)
        print(f"  Updated messages_sent: {updated['messages_sent']}")
        
        # Verify
        if result['status'] == 'success':
            expected = initial['messages_sent'] + 1
            passed = updated['messages_sent'] == expected
            print_result(
                "send_email() with is_ai_generated=False",
                passed,
                f"Expected: {expected}, Got: {updated['messages_sent']}"
            )
        else:
            print(f"  {YELLOW}⚠ WARNING{RESET} - Email send failed (may be expected in test env)")
            passed = updated['messages_sent'] > initial['messages_sent']
            print_result(
                "Metrics updated despite email failure",
                passed,
                f"Initial: {initial['messages_sent']}, Updated: {updated['messages_sent']}"
            )
        
        return passed
        
    except Exception as e:
        print(f"  {RED}✗ ERROR{RESET} - Exception during test: {e}")
        return False


async def test_record_ai_message():
    """Test 5: record_ai_message() updates ai_messages_sent in both tables"""
    print_header("TEST 5: record_ai_message() via CostControlService")
    
    # Get initial metrics from both tables
    initial_metrics = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    initial_summary = get_billing_summary_metrics(TEST_STORE_ID)
    
    print(f"  Initial store_metrics_daily.ai_messages_sent: {initial_metrics['ai_messages_sent']}")
    print(f"  Initial store_billing_summaries.ai_messages_sent: {initial_summary['ai_messages_sent']}")
    
    try:
        # Record AI message
        result = await CostControlService.record_ai_message(TEST_STORE_ID)
        print(f"  record_ai_message result: {result}")
        
        # Get updated metrics from both tables
        updated_metrics = get_current_metrics(TEST_STORE_ID, TEST_DATE)
        updated_summary = get_billing_summary_metrics(TEST_STORE_ID)
        
        print(f"  Updated store_metrics_daily.ai_messages_sent: {updated_metrics['ai_messages_sent']}")
        print(f"  Updated store_billing_summaries.ai_messages_sent: {updated_summary['ai_messages_sent']}")
        
        # Verify both tables were updated
        metrics_passed = updated_metrics['ai_messages_sent'] > initial_metrics['ai_messages_sent']
        summary_passed = updated_summary['ai_messages_sent'] > initial_summary['ai_messages_sent']
        
        print_result(
            "store_metrics_daily updated",
            metrics_passed,
            f"Initial: {initial_metrics['ai_messages_sent']}, Updated: {updated_metrics['ai_messages_sent']}"
        )
        
        print_result(
            "store_billing_summaries updated",
            summary_passed,
            f"Initial: {initial_summary['ai_messages_sent']}, Updated: {updated_summary['ai_messages_sent']}"
        )
        
        return metrics_passed and summary_passed
        
    except Exception as e:
        print(f"  {RED}✗ ERROR{RESET} - Exception during test: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests"""
    print("\n" + "=" * 70)
    print(" POST-PURCHASE CAMPAIGN METRICS FIX - TEST SUITE")
    print(" Using Local Development Database (No Mocks)")
    print("=" * 70)
    print(f"\nTest Store ID: {TEST_STORE_ID}")
    print(f"Test Date: {TEST_DATE}")
    
    results = []
    
    # Run all tests
    results.append(("Direct Increment AI Messages", await test_direct_increment_ai_messages()))
    results.append(("Direct Increment Messages", await test_direct_increment_messages()))
    results.append(("Send Email with AI Generated", await test_send_email_with_ai_generated()))
    results.append(("Send Email without AI Generated", await test_send_email_without_ai_generated()))
    results.append(("Record AI Message", await test_record_ai_message()))
    
    # Print summary
    print_header("TEST SUMMARY")
    
    passed = sum(1 for _, result in results if result)
    failed = sum(1 for _, result in results if not result)
    
    for test_name, result in results:
        status = f"{GREEN}PASS{RESET}" if result else f"{RED}FAIL{RESET}"
        print(f"  {status} - {test_name}")
    
    print(f"\n  Total: {passed} passed, {failed} failed out of {len(results)} tests")
    
    if failed == 0:
        print(f"\n  {GREEN}🎉 All tests passed!{RESET}")
        print(f"  The post-purchase metrics fix is working correctly.")
    else:
        print(f"\n  {RED}⚠ Some tests failed.{RESET}")
        print(f"  Please review the output above for details.")
    
    # Show final metrics state
    print_header("FINAL METRICS STATE")
    final_metrics = get_current_metrics(TEST_STORE_ID, TEST_DATE)
    print(f"  store_metrics_daily ({TEST_DATE}):")
    print(f"    messages_sent:      {final_metrics['messages_sent']}")
    print(f"    ai_messages_sent:   {final_metrics['ai_messages_sent']}")
    print(f"    emails_sent:        {final_metrics['emails_sent']}")
    print(f"    revenue_attributed: ${final_metrics['revenue_attributed']:.2f}")
    
    return failed == 0


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
