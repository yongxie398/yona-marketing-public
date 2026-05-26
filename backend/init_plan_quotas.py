#!/usr/bin/env python3
"""
Initialize plan quotas for Yona Marketing

This script sets up default plans and quotas for different plans.
"""

from app.db import engine
from app.models.billing import PlanCreate, PlanQuotaCreate
from sqlalchemy import text
from sqlalchemy.orm import Session

def init_plans_and_quotas():
    """Initialize default plans and quotas"""
    with Session(engine) as session:
        try:
            # Check if plans already exist
            result = session.execute(text("SELECT COUNT(*) FROM plans"))
            existing_plans = result.fetchone()[0]
            if existing_plans > 0:
                print("Plans already exist, skipping initialization")
                return
        
            # Define default plans
            default_plans = [
                {
                    "id": "starter-plan-id",
                    "name": "Starter Plan",
                    "description": "Perfect for small businesses getting started with AI marketing",
                    "price": 29.0,
                    "billing_cycle": "monthly",
                    "is_active": True
                },
                {
                    "id": "professional-plan-id",
                    "name": "Professional Plan",
                    "description": "For growing businesses that need more capacity and features",
                    "price": 99.0,
                    "billing_cycle": "monthly",
                    "is_active": True
                },
                {
                    "id": "enterprise-plan-id",
                    "name": "Enterprise Plan",
                    "description": "For large businesses with high volume needs and premium support",
                    "price": 299.0,
                    "billing_cycle": "monthly",
                    "is_active": True
                }
            ]
            
            # Insert plans
            for plan_data in default_plans:
                session.execute(
                    text("""
                        INSERT INTO plans (id, name, description, price, billing_cycle, is_active)
                        VALUES (:id, :name, :description, :price, :billing_cycle, :is_active)
                    """),
                    plan_data
                )
            
            # Commit plans first
            session.commit()
            print(f"Successfully initialized {len(default_plans)} plans")
        
            # Define default quotas for different plans
            default_quotas = [
                # Starter Plan
                {"plan_id": "starter-plan-id", "metric": "users", "limit": 5, "description": "Maximum number of users"},
                {"plan_id": "starter-plan-id", "metric": "contacts", "limit": 1000, "description": "Maximum number of contacts"},
                {"plan_id": "starter-plan-id", "metric": "campaigns", "limit": 10, "description": "Maximum number of campaigns per month"},
                {"plan_id": "starter-plan-id", "metric": "messages", "limit": 10000, "description": "Maximum number of messages per month"},
                {"plan_id": "starter-plan-id", "metric": "ai_generations", "limit": 1000, "description": "Maximum number of AI generations per month"},
                
                # Professional Plan
                {"plan_id": "professional-plan-id", "metric": "users", "limit": 20, "description": "Maximum number of users"},
                {"plan_id": "professional-plan-id", "metric": "contacts", "limit": 10000, "description": "Maximum number of contacts"},
                {"plan_id": "professional-plan-id", "metric": "campaigns", "limit": 100, "description": "Maximum number of campaigns per month"},
                {"plan_id": "professional-plan-id", "metric": "messages", "limit": 100000, "description": "Maximum number of messages per month"},
                {"plan_id": "professional-plan-id", "metric": "ai_generations", "limit": 10000, "description": "Maximum number of AI generations per month"},
                
                # Enterprise Plan
                {"plan_id": "enterprise-plan-id", "metric": "users", "limit": 100, "description": "Maximum number of users"},
                {"plan_id": "enterprise-plan-id", "metric": "contacts", "limit": 100000, "description": "Maximum number of contacts"},
                {"plan_id": "enterprise-plan-id", "metric": "campaigns", "limit": 1000, "description": "Maximum number of campaigns per month"},
                {"plan_id": "enterprise-plan-id", "metric": "messages", "limit": 1000000, "description": "Maximum number of messages per month"},
                {"plan_id": "enterprise-plan-id", "metric": "ai_generations", "limit": 100000, "description": "Maximum number of AI generations per month"},
            ]
            
            # Insert quotas
            for quota_data in default_quotas:
                session.execute(
                    text("""
                        INSERT INTO plan_quotas (plan_id, metric, limit, description)
                        VALUES (:plan_id, :metric, :limit, :description)
                    """),
                    quota_data
                )
            
            # Commit changes
            session.commit()
            print(f"Successfully initialized {len(default_quotas)} plan quotas")
        
        except Exception as e:
            session.rollback()
            print(f"Error initializing plans and quotas: {e}")

if __name__ == "__main__":
    print("Initializing plans and quotas...")
    init_plans_and_quotas()
    print("Done!")