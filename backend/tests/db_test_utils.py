"""
Database Test Utilities for Refund and Unsubscribe Features

This module provides utilities for testing with the local PostgreSQL database.
All tests use real database operations - no mocks.
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine, get_db
from app.models.email_preference import EmailPreference


class TestDataManager:
    """Manages test data creation and cleanup for database tests."""
    
    def __init__(self):
        self.test_data_ids = {
            'stores': [],
            'customers': [],
            'plans': [],
            'subscriptions': [],
            'invoices': [],
            'refund_requests': [],
            'email_preferences': [],
            'unsubscribe_logs': [],
            'cancellation_requests': [],
        }
        self._db_session = None
    
    def _get_db_session(self) -> Session:
        """Get or create a database session for ORM operations."""
        if self._db_session is None:
            self._db_session = next(get_db())
        return self._db_session
    
    def _get_or_create_test_tenant(self) -> str:
        """Get an existing tenant or create one for testing."""
        with engine.connect() as conn:
            # Try to get an existing tenant
            result = conn.execute(text("SELECT id FROM tenants LIMIT 1"))
            row = result.fetchone()
            if row:
                return str(row[0])
            
            # Create a test tenant if none exists
            tenant_id = str(uuid.uuid4())
            conn.execute(text("""
                INSERT INTO tenants (id, name, created_at, updated_at)
                VALUES (:id, 'Test Tenant', NOW(), NOW())
            """), {"id": tenant_id})
            conn.commit()
            return tenant_id
    
    def create_test_store(
        self,
        domain: str = "test-store.myshopify.com",
        name: str = "Test Store",
        access_token: str = "test_token_123",
        plan_display_name: str = "Growth"
    ) -> str:
        """Create a test store and return its ID."""
        store_id = str(uuid.uuid4())
        tenant_id = self._get_or_create_test_tenant()
        
        with engine.connect() as conn:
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
                    :domain, :plan
                )
            """), {
                "id": store_id,
                "tenant_id": tenant_id,
                "platform_store_id": f"test_{store_id[:8]}",
                "domain": domain,
                "name": name,
                "token": access_token,
                "plan": plan_display_name
            })
            conn.commit()
        
        self.test_data_ids['stores'].append(store_id)
        return store_id
    
    def create_test_customer(
        self,
        store_id: str,
        email: str = "test@example.com",
        first_name: str = "Test",
        last_name: str = "Customer"
    ) -> str:
        """Create a test customer and return its ID."""
        customer_id = str(uuid.uuid4())
        
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO customers (
                    id, store_id, external_customer_id, email, first_name, last_name,
                    created_at, email_opt_in, sms_opt_in, updated_at
                ) VALUES (
                    :id, :store_id, :external_id, :email, :first_name, :last_name,
                    NOW(), true, false, NOW()
                )
            """), {
                "id": customer_id,
                "store_id": store_id,
                "external_id": f"cust_{customer_id[:8]}",
                "email": email,
                "first_name": first_name,
                "last_name": last_name
            })
            conn.commit()
        
        self.test_data_ids['customers'].append(customer_id)
        return customer_id
    
    def create_test_plan(
        self,
        name: str = "Test Plan",
        slug: Optional[str] = None,
        price_monthly: float = 29.00,
        is_active: bool = True
    ) -> str:
        """Create a test plan and return its ID."""
        plan_id = str(uuid.uuid4())
        
        # Generate unique slug if not provided
        if slug is None:
            slug = f"test-plan-{plan_id[:8]}"
        
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO plans (
                    id, name, slug, description, price_monthly, price_annually,
                    revenue_share_percentage, free_tier_amount, ai_budget_monthly,
                    ai_messages_limit, features, is_active, created_at, updated_at,
                    first_month_free, is_recommended
                ) VALUES (
                    :id, :name, :slug, 'Test plan description', :price_monthly, :price_annually,
                    5.0, 0.0, 50.0, 1000, '{}', :is_active, NOW(), NOW(),
                    false, false
                )
            """), {
                "id": plan_id,
                "name": name,
                "slug": slug,
                "price_monthly": price_monthly,
                "price_annually": price_monthly * 10,  # Annual price (10 months)
                "is_active": is_active
            })
            conn.commit()
        
        self.test_data_ids['plans'].append(plan_id)
        return plan_id
    
    def create_test_subscription(
        self,
        store_id: str,
        status: str = "active",
        plan_id: Optional[str] = None
    ) -> str:
        """Create a test subscription and return its ID.
        
        If a subscription already exists for this store, return the existing one.
        """
        # Check if subscription already exists for this store
        with engine.connect() as conn:
            result = conn.execute(text(
                "SELECT id FROM subscriptions WHERE store_id = :store_id LIMIT 1"
            ), {"store_id": store_id})
            row = result.fetchone()
            if row:
                # Return existing subscription
                existing_id = str(row[0])
                if existing_id not in self.test_data_ids['subscriptions']:
                    self.test_data_ids['subscriptions'].append(existing_id)
                return existing_id
        
        # Create new subscription
        subscription_id = str(uuid.uuid4())
        
        # Create a plan if not provided
        if plan_id is None:
            plan_id = self.create_test_plan()
        
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO subscriptions (
                    id, store_id, plan_id, status,
                    current_period_start, current_period_end,
                    cancel_at_period_end, created_at, updated_at
                ) VALUES (
                    :id, :store_id, :plan_id, :status,
                    NOW(), NOW() + INTERVAL '30 days',
                    false, NOW(), NOW()
                )
            """), {
                "id": subscription_id,
                "store_id": store_id,
                "plan_id": plan_id,
                "status": status
            })
            conn.commit()
        
        self.test_data_ids['subscriptions'].append(subscription_id)
        return subscription_id
    
    def create_test_invoice(
        self,
        store_id: str,
        subscription_id: Optional[str] = None,
        amount: float = 50.00,
        status: str = "paid",
        days_ago: int = 5
    ) -> str:
        """Create a test invoice and return its ID."""
        invoice_id = str(uuid.uuid4())
        
        # Create a subscription if not provided
        if subscription_id is None:
            subscription_id = self.create_test_subscription(store_id=store_id)
        
        invoice_number = f"INV-{uuid.uuid4().hex[:8].upper()}"
        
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
        
        self.test_data_ids['invoices'].append(invoice_id)
        return invoice_id
    
    def create_test_email_preferences(
        self,
        customer_id: str,
        store_id: str,
        marketing: bool = True,
        all_marketing: bool = True,
        cart_abandonment: bool = True,
        browse_abandonment: bool = True,
        post_purchase: bool = True,
        repeat_purchase: bool = True
    ) -> str:
        """Create test email preferences using ORM and return its ID."""
        db = self._get_db_session()
        
        preference = EmailPreference(
            customer_id=customer_id,
            store_id=store_id,
            cart_abandonment=cart_abandonment,
            browse_abandonment=browse_abandonment,
            post_purchase=post_purchase,
            repeat_purchase=repeat_purchase,
            marketing=marketing,
            all_marketing=all_marketing
        )
        
        db.add(preference)
        db.commit()
        db.refresh(preference)
        
        pref_id = str(preference.id)
        self.test_data_ids['email_preferences'].append(pref_id)
        return pref_id
    
    def create_test_refund_request(
        self,
        store_id: str,
        invoice_id: str,
        amount: float = 50.00,
        status: str = "pending",
        reason_category: str = "billing_error",
        reason_details: str = "Test refund reason"
    ) -> str:
        """Create a test refund request and return its ID."""
        refund_id = str(uuid.uuid4())
        
        with engine.connect() as conn:
            conn.execute(text("""
                INSERT INTO refund_requests (
                    id, store_id, invoice_id, amount_requested, status,
                    reason_category, reason_details, currency,
                    created_at, updated_at
                ) VALUES (
                    :id, :store_id, :invoice_id, :amount, :status,
                    :reason_category, :reason_details, 'USD',
                    NOW(), NOW()
                )
            """), {
                "id": refund_id,
                "store_id": store_id,
                "invoice_id": invoice_id,
                "amount": amount,
                "status": status,
                "reason_category": reason_category,
                "reason_details": reason_details
            })
            conn.commit()
        
        self.test_data_ids['refund_requests'].append(refund_id)
        return refund_id
    
    def cleanup_all(self):
        """Clean up all test data in reverse order to respect foreign keys."""
        # Close any existing session first
        if self._db_session:
            self._db_session.close()
            self._db_session = None
        
        with engine.connect() as conn:
            # Delete in reverse order of dependencies
            # First delete ALL refund_requests for tracked stores/invoices
            # (including those created by services, not just test_data_manager)
            for store_id in self.test_data_ids['stores']:
                conn.execute(text("DELETE FROM refund_requests WHERE store_id = :store_id"), {"store_id": store_id})
            
            for invoice_id in self.test_data_ids['invoices']:
                conn.execute(text("DELETE FROM refund_requests WHERE invoice_id = :invoice_id"), {"invoice_id": invoice_id})
            
            # Also delete any explicitly tracked refund requests
            for refund_id in self.test_data_ids['refund_requests']:
                conn.execute(text("DELETE FROM refund_requests WHERE id = :id"), {"id": refund_id})
            
            for cancel_id in self.test_data_ids['cancellation_requests']:
                conn.execute(text("DELETE FROM cancellation_requests WHERE id = :id"), {"id": cancel_id})
            
            # Delete unsubscribe_logs for tracked customers (must be before customers)
            for customer_id in self.test_data_ids['customers']:
                conn.execute(text("DELETE FROM unsubscribe_logs WHERE customer_id = :customer_id"), {"customer_id": customer_id})
            
            for log_id in self.test_data_ids['unsubscribe_logs']:
                conn.execute(text("DELETE FROM unsubscribe_logs WHERE id = :id"), {"id": log_id})
            
            # Delete email_preferences for tracked customers/stores
            for customer_id in self.test_data_ids['customers']:
                conn.execute(text("DELETE FROM email_preferences WHERE customer_id = :customer_id"), {"customer_id": customer_id})
            
            for store_id in self.test_data_ids['stores']:
                conn.execute(text("DELETE FROM email_preferences WHERE store_id = :store_id"), {"store_id": store_id})
            
            for pref_id in self.test_data_ids['email_preferences']:
                conn.execute(text("DELETE FROM email_preferences WHERE id = :id"), {"id": pref_id})
            
            # Delete invoices (child of subscriptions)
            for invoice_id in self.test_data_ids['invoices']:
                conn.execute(text("DELETE FROM invoices WHERE id = :id"), {"id": invoice_id})
            
            # Delete subscriptions (child of stores and plans)
            for sub_id in self.test_data_ids['subscriptions']:
                conn.execute(text("DELETE FROM subscriptions WHERE id = :id"), {"id": sub_id})
            
            # Delete customers (child of stores)
            for customer_id in self.test_data_ids['customers']:
                conn.execute(text("DELETE FROM customers WHERE id = :id"), {"id": customer_id})
            
            # Delete stores
            for store_id in self.test_data_ids['stores']:
                conn.execute(text("DELETE FROM stores WHERE id = :id"), {"id": store_id})
            
            # Delete plans (no foreign keys to other tables)
            for plan_id in self.test_data_ids['plans']:
                conn.execute(text("DELETE FROM plans WHERE id = :id"), {"id": plan_id})
            
            conn.commit()
        
        # Clear the tracking lists
        for key in self.test_data_ids:
            self.test_data_ids[key] = []


def query_db(query: str, params: Dict[str, Any] = None) -> list:
    """Execute a query and return results."""
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        return [dict(row._mapping) for row in result]


def query_single(query: str, params: Dict[str, Any] = None) -> Optional[Dict[str, Any]]:
    """Execute a query and return a single result or None."""
    results = query_db(query, params)
    return results[0] if results else None


# Context manager for test data
test_data_manager = TestDataManager()
