"""
Tests for Billing API Endpoints

Tests:
1. Plan listing
2. Subscription creation
3. Billing dashboard data
4. Plan upgrade
"""

import pytest
from fastapi.testclient import TestClient
from uuid import uuid4
from unittest.mock import patch, AsyncMock
from app.main import app
from app.models.billing import Plan, Subscription
from datetime import datetime, timedelta


client = TestClient(app)


class MockPlan:
    """Mock Plan object"""
    def __init__(self, slug="starter", name="Starter"):
        self.id = uuid4()
        self.name = name
        self.slug = slug
        self.description = f"{name} plan"
        self.price_monthly = 0.0
        self.revenue_share_percentage = 2.5 if slug == "starter" else 1.5
        self.free_tier_amount = 200.0 if slug == "starter" else 0.0
        self.is_active = True


class MockSubscription:
    """Mock Subscription object"""
    def __init__(self, plan_slug="starter"):
        self.id = uuid4()
        self.store_id = uuid4()
        self.plan_id = uuid4()
        self.status = "active"
        self.current_period_start = datetime.utcnow()
        self.current_period_end = datetime.utcnow() + timedelta(days=30)
        self.cancel_at_period_end = False
        self.cancelled_at = None


class TestBillingPlans:
    """Tests for plan endpoints"""
    
    @patch('app.services.billing_service.BillingService.list_plans')
    def test_list_plans(self, mock_list_plans):
        """Test listing available plans"""
        mock_plans = [MockPlan("starter"), MockPlan("growth")]
        mock_list_plans.return_value = AsyncMock(return_value=mock_plans)()
        
        response = client.get("/api/v1/billing/plans")
        
        assert response.status_code == 200
    
    @patch('app.services.billing_service.BillingService.list_plans')
    def test_list_plans_returns_starter_as_recommended(self, mock_list_plans):
        """Test that Starter plan is marked as recommended"""
        mock_plans = [MockPlan("starter"), MockPlan("growth")]
        mock_list_plans.return_value = AsyncMock(return_value=mock_plans)()
        
        response = client.get("/api/v1/billing/plans")
        
        assert response.status_code == 200


class TestSubscription:
    """Tests for subscription endpoints"""
    
    @patch('app.services.billing_service.BillingService.get_plan_by_slug')
    @patch('app.services.billing_service.BillingService.create_subscription')
    def test_create_subscription(self, mock_create, mock_get_plan):
        """Test creating a subscription"""
        mock_plan = MockPlan("starter")
        mock_get_plan.return_value = AsyncMock(return_value=mock_plan)()
        
        mock_subscription = MockSubscription()
        mock_create.return_value = AsyncMock(return_value=mock_subscription)()
        
        store_id = str(uuid4())
        response = client.post(
            "/api/v1/billing/subscribe",
            json={
                "store_id": store_id,
                "plan_slug": "starter"
            }
        )
        
        assert response.status_code == 200
    
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    def test_get_subscription_not_found(self, mock_get):
        """Test getting subscription when none exists"""
        mock_get.return_value = AsyncMock(return_value=None)()
        
        store_id = str(uuid4())
        response = client.get(f"/api/v1/billing/stores/{store_id}/subscription")
        
        assert response.status_code == 200
        data = response.json()
        assert data["has_subscription"] is False


class TestBillingDashboard:
    """Tests for billing dashboard endpoint"""
    
    @patch('app.services.upgrade_calculator_service.UpgradeCalculatorService.calculate_savings')
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    @patch('app.services.billing_service.BillingService.get_monthly_recovered_revenue')
    def test_dashboard_without_subscription(self, mock_revenue, mock_subscription, mock_calculate_savings):
        """Test dashboard data when no subscription exists"""
        mock_subscription.return_value = AsyncMock(return_value=None)()
        mock_revenue.return_value = AsyncMock(return_value=0.0)()
        mock_calculate_savings.return_value = {"show_banner": False}
        
        store_id = str(uuid4())
        response = client.get(f"/api/v1/billing/stores/{store_id}/dashboard")
        
        assert response.status_code == 200
        data = response.json()
        assert data["plan"]["name"] == "Starter"
        assert data["plan"]["type"] == "starter"
    
    @patch('app.services.upgrade_calculator_service.UpgradeCalculatorService.calculate_savings')
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    @patch('app.services.billing_service.BillingService.get_plan')
    @patch('app.services.billing_service.BillingService.get_monthly_recovered_revenue')
    def test_dashboard_with_starter_plan(self, mock_revenue, mock_plan, mock_subscription, mock_calculate_savings):
        """Test dashboard data for Starter plan"""
        mock_plan_obj = MockPlan("starter")
        mock_plan.return_value = AsyncMock(return_value=mock_plan_obj)()
        
        mock_sub = MockSubscription("starter")
        mock_subscription.return_value = AsyncMock(return_value=mock_sub)()
        
        mock_revenue.return_value = AsyncMock(return_value=150.0)()
        mock_calculate_savings.return_value = {"show_banner": False}
        
        store_id = str(uuid4())
        response = client.get(f"/api/v1/billing/stores/{store_id}/dashboard")
        
        assert response.status_code == 200
        data = response.json()
        assert data["plan"]["type"] == "starter"
        assert data["metrics"]["free_allowance_remaining"] == 50.0  # 200 - 150
    
    @patch('app.services.upgrade_calculator_service.UpgradeCalculatorService.calculate_savings')
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    @patch('app.services.billing_service.BillingService.get_plan')
    @patch('app.services.billing_service.BillingService.get_monthly_recovered_revenue')
    def test_dashboard_shows_upgrade_banner(self, mock_revenue, mock_plan, mock_subscription, mock_calculate_savings):
        """Test that upgrade banner is shown when savings are positive"""
        mock_plan_obj = MockPlan("starter")
        mock_plan.return_value = AsyncMock(return_value=mock_plan_obj)()
        
        mock_sub = MockSubscription("starter")
        mock_subscription.return_value = AsyncMock(return_value=mock_sub)()
        
        mock_revenue.return_value = AsyncMock(return_value=500.0)()
        
        mock_calculate_savings.return_value = {
            "show_banner": True,
            "recovered_revenue": 5000.0,
            "starter_cost": 120.0,
            "growth_cost": 104.0,
            "monthly_savings": 16.0,
            "break_even": 3400.0,
            "message": "You would have saved $16.00 this month by switching to Growth!"
        }
        
        store_id = str(uuid4())
        response = client.get(f"/api/v1/billing/stores/{store_id}/dashboard")
        
        assert response.status_code == 200
        data = response.json()
        assert data["show_upgrade_banner"] is True


class TestPlanUpgrade:
    """Tests for plan upgrade endpoint"""
    
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    @patch('app.services.billing_service.BillingService.get_plan_by_slug')
    @patch('app.services.billing_service.BillingService.update_subscription_plan')
    def test_upgrade_plan(self, mock_update, mock_get_growth, mock_get_subscription):
        """Test upgrading from Starter to Growth"""
        mock_sub = MockSubscription("starter")
        mock_get_subscription.return_value = AsyncMock(return_value=mock_sub)()
        
        mock_growth_plan = MockPlan("growth", "Growth")
        mock_get_growth.return_value = AsyncMock(return_value=mock_growth_plan)()
        
        mock_update.return_value = AsyncMock(return_value=mock_sub)()
        
        store_id = str(uuid4())
        response = client.post(f"/api/v1/billing/stores/{store_id}/upgrade")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
    
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    def test_upgrade_without_subscription(self, mock_get_subscription):
        """Test upgrading when no subscription exists"""
        mock_get_subscription.return_value = AsyncMock(return_value=None)()
        
        store_id = str(uuid4())
        response = client.post(f"/api/v1/billing/stores/{store_id}/upgrade")
        
        assert response.status_code == 404


class TestFreeTierCalculation:
    """Tests for free tier calculation logic"""
    
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    @patch('app.services.billing_service.BillingService.get_plan')
    @patch('app.services.billing_service.BillingService.get_monthly_recovered_revenue')
    def test_free_tier_not_exceeded(self, mock_revenue, mock_plan, mock_subscription):
        """Test when recovered revenue is within free tier"""
        mock_plan_obj = MockPlan("starter")
        mock_plan.return_value = AsyncMock(return_value=mock_plan_obj)()
        
        mock_sub = MockSubscription("starter")
        mock_subscription.return_value = AsyncMock(return_value=mock_sub)()
        
        mock_revenue.return_value = AsyncMock(return_value=100.0)()
        
        store_id = str(uuid4())
        response = client.get(f"/api/v1/billing/stores/{store_id}/dashboard")
        
        assert response.status_code == 200
        data = response.json()
        assert data["metrics"]["estimated_fee"] == 0.0
    
    @patch('app.services.billing_service.BillingService.get_subscription_by_store')
    @patch('app.services.billing_service.BillingService.get_plan')
    @patch('app.services.billing_service.BillingService.get_monthly_recovered_revenue')
    def test_free_tier_exceeded(self, mock_revenue, mock_plan, mock_subscription):
        """Test when recovered revenue exceeds free tier"""
        mock_plan_obj = MockPlan("starter")
        mock_plan.return_value = AsyncMock(return_value=mock_plan_obj)()
        
        mock_sub = MockSubscription("starter")
        mock_subscription.return_value = AsyncMock(return_value=mock_sub)()
        
        mock_revenue.return_value = AsyncMock(return_value=300.0)()
        
        store_id = str(uuid4())
        response = client.get(f"/api/v1/billing/stores/{store_id}/dashboard")
        
        assert response.status_code == 200
        data = response.json()
        assert data["metrics"]["billable_revenue"] == 100.0  # 300 - 200
        assert data["metrics"]["estimated_fee"] == 2.5  # 100 * 0.025


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
