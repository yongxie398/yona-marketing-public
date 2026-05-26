from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text, engine
from typing import List, Optional
from uuid import UUID
from datetime import datetime

from app.db import get_db
from app.services.database_service import DatabaseService
from app.services.platform_safety_service import PlatformSafetyService
from app.api.api_v1.endpoints.auth import verify_api_key
from app.models import *

router = APIRouter()

@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return await DatabaseService.health_check()

@router.post("/tenants", response_model=Tenant)
async def create_tenant(tenant: TenantCreate):
    """Create a new tenant"""
    try:
        return await DatabaseService.create_tenant(tenant)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create tenant: {str(e)}")

@router.get("/tenants/{tenant_id}", response_model=Tenant)
async def get_tenant(tenant_id: UUID):
    """Get tenant by ID"""
    tenant = await DatabaseService.get_tenant(tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant

@router.post("/stores", response_model=Store)
async def create_store(store: StoreCreate):
    """Create a new store"""
    try:
        return await DatabaseService.create_store(store)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create store: {str(e)}")

@router.get("/stores/{store_id}", response_model=Store)
async def get_store(store_id: UUID):
    """Get store by ID"""
    store = await DatabaseService.get_store(store_id)
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    return store

@router.post("/customers", response_model=Customer)
async def create_customer(customer: CustomerCreate):
    """Create a new customer"""
    try:
        return await DatabaseService.create_customer(customer)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create customer: {str(e)}")

@router.get("/customers/{customer_id}", response_model=Customer)
async def get_customer(customer_id: str):
    """Get customer by ID"""
    customer = await DatabaseService.get_customer(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer

@router.post("/events", response_model=Event)
async def create_event(event: EventCreate):
    """Create a new event"""
    try:
        return await DatabaseService.create_event(event)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create event: {str(e)}")

@router.post("/ai-contexts", response_model=AIContext)
async def create_ai_context(context: AIContextCreate):
    """Create a new AI context"""
    try:
        return await DatabaseService.create_ai_context(context)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create AI context: {str(e)}")

@router.post("/ai-decisions", response_model=AIDecision)
async def create_ai_decision(decision: AIDecisionCreate):
    """Create a new AI decision"""
    try:
        return await DatabaseService.create_ai_decision(decision)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create AI decision: {str(e)}")

@router.get("/database-status")
async def database_status():
    """Get database connection status and schema information"""
    try:
        # Test database connectivity
        health = await DatabaseService.health_check()
        
        # Get table counts
        with Session(engine) as session:
            table_counts = {}
            tables = [
                'tenants', 'stores', 'customers', 'orders',
                'events', 'ai_contexts', 'ai_decisions',
                'messages', 'revenue_attributions'
            ]
            
            for table in tables:
                try:
                    result = session.execute(text(f"SELECT COUNT(*) FROM {table}"))
                    count = result.fetchone()[0]
                    table_counts[table] = count
                except Exception:
                    table_counts[table] = "N/A"
        
        return {
            "database_health": health,
            "table_counts": table_counts,
            "schema_version": "PRD-compliant",
            "last_updated": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get database status: {str(e)}")

@router.get("/config")
async def get_system_config():
    """Get system configuration"""
    return {
        "app_name": "Yona Marketing",
        "version": "1.0.0",
        "environment": "development",
        "database_type": "PostgreSQL",
        "schema_compliance": "PRD",
        "features": [
            "Multi-tenancy",
            "AI Decision Engine",
            "Real-time Analytics",
            "Shopify Integration"
        ]
    }

@router.get("/analytics/overview")
async def get_analytics_overview():
    """Get analytics overview data"""
    try:
        with Session(engine) as session:
            # Get basic metrics
            tenant_count = session.execute(text("SELECT COUNT(*) FROM tenants")).fetchone()[0]
            store_count = session.execute(text("SELECT COUNT(*) FROM stores")).fetchone()[0]
            customer_count = session.execute(text("SELECT COUNT(*) FROM customers")).fetchone()[0]
            event_count = session.execute(text("SELECT COUNT(*) FROM events")).fetchone()[0]
            
            return {
                "metrics": {
                    "tenants": tenant_count,
                    "stores": store_count,
                    "customers": customer_count,
                    "events": event_count
                },
                "period": "all_time",
                "generated_at": datetime.utcnow().isoformat()
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get analytics: {str(e)}")


@router.post("/platform-safety/pause")
async def pause_system(api_key_valid: bool = Depends(verify_api_key)):
    """Pause all campaign processing platform-wide"""
    result = await PlatformSafetyService.pause_system()
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("message", "Failed to pause system"))
    return result


@router.post("/platform-safety/resume")
async def resume_system(api_key_valid: bool = Depends(verify_api_key)):
    """Resume all campaign processing platform-wide"""
    result = await PlatformSafetyService.resume_system()
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("message", "Failed to resume system"))
    return result


@router.get("/platform-safety/status")
async def get_platform_safety_status(api_key_valid: bool = Depends(verify_api_key)):
    """Get platform safety status and cost metrics"""
    is_paused = await PlatformSafetyService.is_system_paused()
    cost_metrics = await PlatformSafetyService.get_platform_cost_metrics()
    return {
        "system_paused": is_paused,
        "cost_metrics": cost_metrics
    }