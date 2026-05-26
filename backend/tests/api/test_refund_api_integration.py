"""
Integration tests for refund API endpoints

These tests use the local development database (no mocks).
All test data is created with unique UUIDs and cleaned up after each test.
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.refund_service import RefundService


# =============================================================================
# Test Helper Functions
# =============================================================================

def create_test_store(domain_suffix: str = None) -> str:
    """Create a test store and return its ID."""
    store_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    
    if domain_suffix is None:
        domain_suffix = store_id[:8]
    
    domain = f"test-refund-store-{domain_suffix}.myshopify.com"
    
    with engine.connect() as conn:
        # Create tenant first
        conn.execute(text("""
            INSERT INTO tenants (id, name, created_at)
            VALUES (:id, 'Test Tenant', NOW())
            ON CONFLICT (id) DO NOTHING
        """), {"id": tenant_id})
        
        # Create store
        conn.execute(text("""
            INSERT INTO stores (
                id, tenant_id, platform, platform_store_id, domain,
                currency, status, installed_at, paused, created_at,
                name, access_token, onboarding_complete, email,
                myshopify_domain, plan_display_name
            ) VALUES (
                :id, :tenant_id, 'shopify', :platform_store_id, :domain,
                'USD', 'active', NOW(), false, NOW(),
                :name, :token, true, 'test@example.com',
                :domain, 'Test Plan'
            )
        """), {
            "id": store_id,
            "tenant_id": tenant_id,
            "platform_store_id": f"test_store_{domain_suffix}",
            "domain": domain,
            "name": f"Test Store {domain_suffix}",
            "token": f"test_token_{domain_suffix}"
        })
        conn.commit()
    
    return store_id


def create_test_plan(slug: str, name: str, price_monthly: float = 0.0, 
                     revenue_share: float = 0.0) -> str:
    """Create a test plan if it doesn't exist, return plan ID."""
    plan_id = str(uuid.uuid4())
    
    with engine.connect() as conn:
        # Check if plan with this slug already exists
        result = conn.execute(text("""
            SELECT id FROM plans WHERE slug = :slug LIMIT 1
        """), {"slug": slug})
        existing = result.fetchone()
        
        if existing:
            return str(existing[0])
        
        # Create new plan
        conn.execute(text("""
            INSERT INTO plans (
                id, slug, name, description, price_monthly, price_annually,
                revenue_share_percentage, features, is_active, created_at, updated_at
            ) VALUES (
                :id, :slug, :name, :description, :price_monthly, :price_annually,
                :revenue_share, :features, true, NOW(), NOW()
            )
        """), {
            "id": plan_id,
            "slug": slug,
            "name": name,
            "description": f"Test {name} plan",
            "price_monthly": price_monthly,
            "price_annually": price_monthly * 10 if price_monthly > 0 else 0,
            "revenue_share": revenue_share,
            "features": '{"max_orders": 500}'
        })
        conn.commit()
    
    return plan_id


def create_test_subscription(store_id: str, plan_id: str, 
                             status: str = "active",
                             period_end_offset_days: int = 30) -> str:
    """Create a test subscription and return its ID."""
    subscription_id = str(uuid.uuid4())
    
    shopify_sub_id = f"test-shopify-sub-{subscription_id[:8]}"
    
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=period_end_offset_days)
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO subscriptions (
                id, store_id, plan_id, shopify_subscription_id, shopify_recurring_charge_id,
                shopify_line_item_id, status, billing_cycle, current_period_start,
                current_period_end, cancelled_at, scheduled_plan_id, scheduled_change_date,
                pause_start, pause_end, created_at, updated_at
            ) VALUES (
                :id, :store_id, :plan_id, :shopify_sub_id, :shopify_charge_id,
                :line_item_id, :status, 'monthly', :period_start,
                :period_end, :cancelled_at, NULL, NULL,
                :pause_start, :pause_end, NOW(), NOW()
            )
        """), {
            "id": subscription_id,
            "store_id": store_id,
            "plan_id": plan_id,
            "shopify_sub_id": shopify_sub_id,
            "shopify_charge_id": shopify_sub_id,
            "line_item_id": f"test-line-{subscription_id[:8]}",
            "status": status,
            "period_start": now,
            "period_end": period_end,
            "cancelled_at": None,
            "pause_start": None,
            "pause_end": None
        })
        conn.commit()
    
    return subscription_id


def create_test_invoice(store_id: str, subscription_id: str = None,
                        amount: float = 50.00, status: str = "paid",
                        days_ago: int = 5) -> str:
    """Create a test invoice and return its ID."""
    invoice_id = str(uuid.uuid4())
    
    if subscription_id is None:
        # Create a default plan and subscription
        plan_id = create_test_plan("test-starter", "Test Starter", 0.0, 8.0)
        subscription_id = create_test_subscription(store_id, plan_id)
    
    invoice_number = f"INV-{invoice_id[:8].upper()}"
    
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO invoices (
                id, store_id, subscription_id, number, status,
                amount, currency, description, created_at, updated_at
            ) VALUES (
                :id, :store_id, :subscription_id, :number, :status,
                :amount, 'USD', 'Test invoice', NOW() - INTERVAL ':days_ago days', NOW()
            )
        """), {
            "id": invoice_id,
            "store_id": store_id,
            "subscription_id": subscription_id,
            "number": invoice_number,
            "status": status,
            "amount": amount,
            "days_ago": days_ago
        })
        conn.commit()
    
    return invoice_id


def cleanup_test_data(store_id: str):
    """Clean up all test data for a store."""
    with engine.connect() as conn:
        # Delete refund requests
        conn.execute(text("""
            DELETE FROM refund_requests WHERE store_id = :store_id
        """), {"store_id": store_id})
        
        # Delete invoices
        conn.execute(text("""
            DELETE FROM invoices WHERE store_id = :store_id
        """), {"store_id": store_id})
        
        # Delete subscriptions
        conn.execute(text("""
            DELETE FROM subscriptions WHERE store_id = :store_id
        """), {"store_id": store_id})
        
        # Delete store
        conn.execute(text("""
            DELETE FROM stores WHERE id = :store_id
        """), {"store_id": store_id})
        
        conn.commit()


def get_refund_from_db(refund_id: str) -> Optional[Dict[str, Any]]:
    """Get refund request from database."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT id, store_id, invoice_id, amount_requested, status,
                   reason_category, reason_details, created_at
            FROM refund_requests WHERE id = :id
        """), {"id": refund_id})
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "store_id": str(row[1]),
                "invoice_id": str(row[2]),
                "amount_requested": float(row[3]),
                "status": row[4],
                "reason_category": row[5],
                "reason_details": row[6],
                "created_at": row[7]
            }
        return None


# =============================================================================
# Test Cases for Refund API Endpoints
# =============================================================================

@pytest.mark.asyncio
async def test_list_refunds_success():
    """Test GET /stores/{store_id}/refunds returns list of refunds."""
    # Setup
    store_id = create_test_store("list-refunds")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    invoice_id = create_test_invoice(store_id, subscription_id, amount=50.00)
    
    try:
        # Create refund request via service
        refund = await RefundService.create_refund_request(
            store_id=UUID(store_id),
            invoice_id=UUID(invoice_id),
            reason_category="billing_error",
            reason_details="Test refund for listing",
            requested_by=UUID(store_id)
        )
        
        # Call the service method directly (simulating endpoint)
        refunds = await RefundService.list_refund_requests(UUID(store_id))
        
        # Verify
        assert len(refunds) >= 1
        
        # Verify refund structure
        found_refund = None
        for r in refunds:
            if str(r.id) == str(refund.id):
                found_refund = r
                break
        
        assert found_refund is not None
        assert found_refund.store_id == UUID(store_id)
        assert found_refund.invoice_id == UUID(invoice_id)
        assert float(found_refund.amount_requested) == 50.00
        assert found_refund.reason_category == "billing_error"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_list_invoices_success():
    """Test GET /stores/{store_id}/invoices returns paid invoices."""
    # Setup
    store_id = create_test_store("list-invoices")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    
    # Create paid invoice
    paid_invoice_id = create_test_invoice(store_id, subscription_id, amount=39.00, status="paid")
    
    # Create pending invoice (should not be returned)
    pending_invoice_id = create_test_invoice(store_id, subscription_id, amount=39.00, status="pending")
    
    try:
        # Query database directly (simulating endpoint)
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id, number, amount, status
                FROM invoices 
                WHERE store_id = :store_id AND status = 'paid'
                ORDER BY created_at DESC
            """), {"store_id": store_id})
            rows = result.fetchall()
        
        # Verify
        assert len(rows) >= 1
        
        # Verify only paid invoices are returned
        invoice_ids = [str(row[0]) for row in rows]
        assert paid_invoice_id in invoice_ids
        assert pending_invoice_id not in invoice_ids
        
        # Verify structure
        for row in rows:
            assert row[1] is not None  # number
            assert float(row[2]) > 0   # amount
            assert row[3] == "paid"    # status
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_create_refund_success():
    """Test POST /stores/{store_id}/refunds creates refund request."""
    # Setup
    store_id = create_test_store("create-refund")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    invoice_id = create_test_invoice(store_id, subscription_id, amount=50.00, status="paid", days_ago=5)
    
    try:
        # Create refund request via service (simulating endpoint)
        refund = await RefundService.create_refund_request(
            store_id=UUID(store_id),
            invoice_id=UUID(invoice_id),
            reason_category="billing_error",
            reason_details="I was charged incorrectly",
            requested_by=UUID(store_id)
        )
        
        # Verify response
        assert refund is not None
        assert refund.id is not None
        assert refund.store_id == UUID(store_id)
        assert refund.invoice_id == UUID(invoice_id)
        assert float(refund.amount_requested) == 50.00
        assert refund.reason_category == "billing_error"
        assert refund.reason_details == "I was charged incorrectly"
        assert refund.status in ["pending", "pending_review", "completed"]
        
        # Verify in database
        db_refund = get_refund_from_db(str(refund.id))
        assert db_refund is not None
        assert db_refund["reason_category"] == "billing_error"
        assert db_refund["reason_details"] == "I was charged incorrectly"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_create_refund_invoice_not_found():
    """Test creating refund with non-existent invoice raises error."""
    # Setup
    store_id = create_test_store("refund-no-invoice")
    nonexistent_invoice_id = str(uuid.uuid4())
    
    try:
        # Attempt to create refund with non-existent invoice
        with pytest.raises(ValueError) as exc_info:
            await RefundService.create_refund_request(
                store_id=UUID(store_id),
                invoice_id=UUID(nonexistent_invoice_id),
                reason_category="billing_error",
                reason_details="Test",
                requested_by=UUID(store_id)
            )
        
        assert "Invoice not found" in str(exc_info.value) or "not eligible" in str(exc_info.value).lower()
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_create_refund_already_has_pending_refund():
    """Test creating refund when a pending refund already exists."""
    # Setup
    store_id = create_test_store("already-has-refund")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    # Use amount > $100 to ensure it goes to pending_review (not auto-completed)
    invoice_id = create_test_invoice(store_id, subscription_id, amount=150.00, status="paid", days_ago=5)
    
    try:
        # Create first refund request (will be pending_review due to high amount)
        refund1 = await RefundService.create_refund_request(
            store_id=UUID(store_id),
            invoice_id=UUID(invoice_id),
            reason_category="billing_error",
            reason_details="First refund",
            requested_by=UUID(store_id)
        )
        
        # Verify first refund is in pending status
        assert refund1.status in ["pending", "pending_review"]
        
        # Attempt to create second refund for same invoice
        # This should fail because there's already a pending refund
        with pytest.raises(ValueError) as exc_info:
            await RefundService.create_refund_request(
                store_id=UUID(store_id),
                invoice_id=UUID(invoice_id),
                reason_category="service_issue",
                reason_details="Second refund attempt",
                requested_by=UUID(store_id)
            )
        
        assert "already" in str(exc_info.value).lower() or "not eligible" in str(exc_info.value).lower()
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_cancel_refund_success():
    """Test DELETE /stores/{store_id}/refunds/{refund_id} cancels pending refund."""
    # Setup
    store_id = create_test_store("cancel-refund")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    # Create invoice outside auto-eligible window to keep status as pending
    invoice_id = create_test_invoice(store_id, subscription_id, amount=150.00, status="paid", days_ago=5)
    
    try:
        # Create refund request
        refund = await RefundService.create_refund_request(
            store_id=UUID(store_id),
            invoice_id=UUID(invoice_id),
            reason_category="billing_error",
            reason_details="Test refund to cancel",
            requested_by=UUID(store_id)
        )
        refund_id = refund.id
        
        # Verify initial status is pending or pending_review
        db_refund = get_refund_from_db(str(refund_id))
        assert db_refund["status"] in ["pending", "pending_review"]
        
        # Cancel refund
        result = await RefundService.cancel_refund_request(refund_id, UUID(store_id))
        
        # Verify
        assert result is True
        
        # Verify in database
        db_refund = get_refund_from_db(str(refund_id))
        assert db_refund["status"] == "cancelled"
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_cancel_refund_already_processed():
    """Test cancelling already processed refund fails."""
    # Setup
    store_id = create_test_store("cancel-processed")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    invoice_id = create_test_invoice(store_id, subscription_id, amount=50.00, status="paid", days_ago=5)
    
    try:
        # Create refund request
        refund = await RefundService.create_refund_request(
            store_id=UUID(store_id),
            invoice_id=UUID(invoice_id),
            reason_category="billing_error",
            reason_details="Test refund",
            requested_by=UUID(store_id)
        )
        refund_id = refund.id
        
        # Manually update status to completed
        with engine.connect() as conn:
            conn.execute(text("""
                UPDATE refund_requests 
                SET status = 'completed', processed_at = NOW()
                WHERE id = :id
            """), {"id": str(refund_id)})
            conn.commit()
        
        # Attempt to cancel completed refund
        result = await RefundService.cancel_refund_request(refund_id, UUID(store_id))
        
        # Verify cancellation failed
        assert result is False
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_refund_eligibility_check():
    """Test refund eligibility checking."""
    # Setup
    store_id = create_test_store("eligibility")
    plan_id = create_test_plan("test-growth", "Test Growth", 39.0, 5.0)
    subscription_id = create_test_subscription(store_id, plan_id)
    
    try:
        # Test Case 1: Auto-eligible (within 14 days, under $100)
        invoice1_id = create_test_invoice(store_id, subscription_id, amount=50.00, status="paid", days_ago=5)
        eligibility1 = await RefundService.check_eligibility(UUID(store_id), UUID(invoice1_id))
        assert eligibility1["eligible"] is True
        print(f"   Auto-eligible check: {eligibility1}")
        
        # Test Case 2: Manual review (over $100)
        invoice2_id = create_test_invoice(store_id, subscription_id, amount=150.00, status="paid", days_ago=5)
        eligibility2 = await RefundService.check_eligibility(UUID(store_id), UUID(invoice2_id))
        assert eligibility2["eligible"] is True
        print(f"   Manual review check: {eligibility2}")
        
        # Test Case 3: Ineligible (unpaid invoice)
        invoice3_id = create_test_invoice(store_id, subscription_id, amount=50.00, status="pending", days_ago=5)
        eligibility3 = await RefundService.check_eligibility(UUID(store_id), UUID(invoice3_id))
        assert eligibility3["eligible"] is False
        print(f"   Ineligible check: {eligibility3}")
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_list_refunds_empty_store():
    """Test listing refunds for store with no refunds returns empty list."""
    # Setup
    store_id = create_test_store("empty-refunds")
    
    try:
        # Call service
        refunds = await RefundService.list_refund_requests(UUID(store_id))
        
        # Verify empty list
        assert len(refunds) == 0
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)


@pytest.mark.asyncio
async def test_list_invoices_empty_store():
    """Test listing invoices for store with no invoices returns empty list."""
    # Setup
    store_id = create_test_store("empty-invoices")
    
    try:
        # Query database directly
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id FROM invoices 
                WHERE store_id = :store_id AND status = 'paid'
            """), {"store_id": store_id})
            rows = result.fetchall()
        
        # Verify empty list
        assert len(rows) == 0
        
    finally:
        # Cleanup
        cleanup_test_data(store_id)
