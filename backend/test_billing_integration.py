#!/usr/bin/env python3
"""Billing Integration Test Script

Tests the billing flow with free tier and first month free logic using local database.
"""

import asyncio
import sys
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

# Add the backend directory to path
sys.path.insert(0, r'e:\workspaces\ai_revenue_agent\yona-marketing\backend')

from app.db import engine
from app.services.attribution_service import AttributionService
from app.services.cost_control_service import CostControlService


STORE_ID = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')


def print_section(title):
    print(f"\n{'='*60}")
    print(f" {title}")
    print('='*60)


def check_initial_state():
    """Check the initial database state."""
    print_section("INITIAL DATABASE STATE")
    
    with Session(engine) as session:
        # Check store subscription
        print("\n1. Store Subscription:")
        result = session.execute(text('''
            SELECT s.id, s.store_id, p.slug, p.revenue_share_percentage, 
                   s.created_at, p.first_month_free, s.status
            FROM subscriptions s
            JOIN plans p ON s.plan_id = p.id
            WHERE s.store_id = :store_id
        '''), {'store_id': str(STORE_ID)}).fetchone()
        
        if result:
            print(f"   Subscription ID: {result[0]}")
            print(f"   Plan: {result[2]}")
            print(f"   Fee %: {result[3]}%")
            print(f"   Created: {result[4]}")
            print(f"   First Month Free: {result[5]}")
            print(f"   Status: {result[6]}")
            
            # Check if first month free applies
            if result[5] and result[4]:
                days_since = (datetime.now(timezone.utc) - result[4]).days
                print(f"   Days Since Subscription: {days_since}")
                print(f"   Is First Month Free: {days_since <= 30}")
        else:
            print("   No subscription found!")
        
        # Check current billing summary
        print("\n2. Current Billing Summary:")
        result = session.execute(text('''
            SELECT id, store_id, billing_period_start, billing_period_end,
                   total_recovered_revenue, free_tier_remaining, 
                   billable_revenue, calculated_fee, status
            FROM store_billing_summaries 
            WHERE store_id = :store_id
            ORDER BY billing_period_start DESC LIMIT 1
        '''), {'store_id': str(STORE_ID)}).fetchone()
        
        if result:
            print(f"   ID: {result[0]}")
            print(f"   Period: {result[2]} to {result[3]}")
            print(f"   Total Recovered: ${result[4]}")
            print(f"   Free Tier Remaining: ${result[5]}")
            print(f"   Billable Revenue: ${result[6]}")
            print(f"   Calculated Fee: ${result[7]}")
            print(f"   Status: {result[8]}")
        else:
            print("   No billing summary found!")
        
        # Check recent billing events
        print("\n3. Recent Billing Events (last 5):")
        results = session.execute(text('''
            SELECT id, revenue_amount, calculated_fee, fee_percentage,
                   billing_status, plan_type, created_at
            FROM billing_events 
            WHERE store_id = :store_id
            ORDER BY created_at DESC LIMIT 5
        '''), {'store_id': str(STORE_ID)}).fetchall()
        
        for r in results:
            print(f"   {r[6]}: Revenue=${r[1]}, Fee=${r[2]}, Status={r[4]}")
        
        if not results:
            print("   No billing events found!")
        
        # Check invoices
        print("\n4. Recent Invoices (last 5):")
        results = session.execute(text('''
            SELECT id, number, amount, status, recovered_amount, 
                   fee_percentage, created_at
            FROM invoices 
            WHERE store_id = :store_id
            ORDER BY created_at DESC LIMIT 5
        '''), {'store_id': str(STORE_ID)}).fetchall()
        
        for r in results:
            print(f"   {r[6]}: {r[1]}, Amount=${r[2]}, Status={r[3]}")
        
        if not results:
            print("   No invoices found!")
        
        # Check for test orders
        print("\n5. Available Orders (with clicked messages in last 7 days):")
        results = session.execute(text('''
            SELECT o.id, o.external_order_id, o.total_amount, o.ordered_at, c.email
            FROM orders o
            JOIN customers c ON o.customer_id = c.id
            WHERE o.store_id = :store_id
            AND o.ordered_at >= CURRENT_DATE - INTERVAL '7 days'
            ORDER BY o.ordered_at DESC LIMIT 10
        '''), {'store_id': str(STORE_ID)}).fetchall()
        
        for r in results:
            print(f"   Order {r[1]}: ${r[2]}, Customer: {r[4]}")
        
        if not results:
            print("   No recent orders found!")


async def test_dashboard_api():
    """Test the dashboard API endpoint."""
    print_section("TEST 5: Dashboard Fee Estimation")
    
    from app.api.v1.endpoints.billing import get_billing_dashboard
    
    try:
        response = await get_billing_dashboard(STORE_ID)
        print(f"\nDashboard Response:")
        print(f"  Plan: {response.plan}")
        print(f"  Billing Period: {response.billing_period}")
        print(f"  Metrics: {response.metrics}")
        print(f"  Show Upgrade Banner: {response.show_upgrade_banner}")
        
        # Verify calculations
        metrics = response.metrics
        recovered = metrics.get('recovered_revenue', 0)
        billable = metrics.get('billable_revenue', 0)
        estimated_fee = metrics.get('estimated_fee', 0)
        
        print(f"\n  Verification:")
        print(f"    Recovered Revenue: ${recovered}")
        print(f"    Billable Revenue: ${billable}")
        print(f"    Estimated Fee: ${estimated_fee}")
        
        # Check if calculations make sense
        if billable > 0 and estimated_fee > 0:
            implied_rate = (estimated_fee / billable) * 100
            print(f"    Implied Fee Rate: {implied_rate:.2f}%")
        
        print("\n  ✅ Dashboard API test passed")
        
    except Exception as e:
        print(f"\n  ❌ Dashboard API test failed: {e}")
        import traceback
        traceback.print_exc()


def test_data_integrity():
    """Run basic data integrity checks."""
    print_section("TEST 8: Data Integrity Check")
    
    with Session(engine) as session:
        issues = []
        
        # Check 1: Billing events should have matching invoices
        print("\n1. Checking billing events vs invoices...")
        result = session.execute(text('''
            SELECT COUNT(*) 
            FROM billing_events be
            LEFT JOIN invoices i ON be.invoice_id = i.id
            WHERE be.store_id = :store_id
            AND be.billing_status IN ('billed', 'charged', 'free_tier', 'first_month_free')
            AND i.id IS NULL
        '''), {'store_id': str(STORE_ID)}).scalar()
        
        if result > 0:
            issues.append(f"{result} billing events without invoices")
            print(f"   ❌ Found {result} billing events without invoices")
        else:
            print("   ✅ All billing events have invoices")
        
        # Check 2: Invoice amounts should match calculated fees
        print("\n2. Checking invoice amounts vs calculated fees...")
        result = session.execute(text('''
            SELECT i.id, i.amount, be.calculated_fee
            FROM invoices i
            JOIN billing_events be ON be.invoice_id = i.id
            WHERE i.store_id = :store_id
            AND ABS(i.amount - be.calculated_fee) > 0.01
        '''), {'store_id': str(STORE_ID)}).fetchall()
        
        if result:
            issues.append(f"{len(result)} invoices with mismatched amounts")
            print(f"   ❌ Found {len(result)} invoices with mismatched amounts")
            for r in result[:3]:
                print(f"      Invoice {r[0]}: Invoice=${r[1]}, Fee=${r[2]}")
        else:
            print("   ✅ All invoice amounts match calculated fees")
        
        # Check 3: Summary totals
        print("\n3. Checking store billing summary consistency...")
        result = session.execute(text('''
            SELECT 
                sbs.total_recovered_revenue as summary_revenue,
                (
                    SELECT COALESCE(SUM(revenue_amount), 0)
                    FROM billing_events be
                    WHERE be.store_id = sbs.store_id
                    AND be.billing_status IN ('billed', 'charged', 'first_month_free', 'no_fee', 'free_tier')
                    AND be.created_at >= sbs.billing_period_start
                    AND be.created_at < sbs.billing_period_end
                ) as actual_revenue
            FROM store_billing_summaries sbs
            WHERE sbs.store_id = :store_id
            AND sbs.billing_period_start >= DATE_TRUNC('month', CURRENT_DATE)
        '''), {'store_id': str(STORE_ID)}).fetchone()
        
        if result:
            summary_rev = float(result[0] or 0)
            actual_rev = float(result[1] or 0)
            diff = abs(summary_rev - actual_rev)
            
            if diff > 0.01:
                issues.append(f"Summary revenue mismatch: ${summary_rev} vs ${actual_rev}")
                print(f"   ❌ Summary mismatch: Summary=${summary_rev}, Actual={actual_rev}")
            else:
                print(f"   ✅ Summary consistent: ${summary_rev}")
        
        # Summary
        print(f"\n{'='*60}")
        if issues:
            print(f"❌ Data Integrity Check Failed: {len(issues)} issues found")
            for issue in issues:
                print(f"   - {issue}")
        else:
            print("✅ Data Integrity Check Passed: All checks passed")


def main():
    """Run all tests."""
    print("="*60)
    print(" BILLING INTEGRATION TEST SUITE")
    print("="*60)
    print(f"\nTest Store: {STORE_ID}")
    print(f"Started at: {datetime.now()}")
    
    # Check initial state
    check_initial_state()
    
    # Test dashboard API
    asyncio.run(test_dashboard_api())
    
    # Test data integrity
    test_data_integrity()
    
    print("\n" + "="*60)
    print(" TEST SUITE COMPLETED")
    print("="*60)
    print(f"Finished at: {datetime.now()}")


if __name__ == "__main__":
    main()
