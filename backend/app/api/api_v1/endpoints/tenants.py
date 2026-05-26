from fastapi import APIRouter, HTTPException
from app.services.database_service import db_service
from typing import Dict, Any

router = APIRouter()

@router.get("/")
async def list_tenants():
    """List all tenants"""
    try:
        tenants = db_service.list_tenants()
        return tenants
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{tenant_id}")
async def get_tenant(tenant_id: int):
    """Get a specific tenant"""
    try:
        tenant = db_service.get_tenant(tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")
        return tenant
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/")
async def create_tenant(tenant_data: Dict[Any, Any]):
    """Create a new tenant"""
    try:
        result = db_service.create_tenant(tenant_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/{tenant_id}")
async def update_tenant(tenant_id: int, tenant_data: Dict[Any, Any]):
    """Update a tenant"""
    try:
        result = db_service.update_tenant(tenant_id, tenant_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{tenant_id}")
async def delete_tenant(tenant_id: int):
    """Delete a tenant"""
    try:
        result = db_service.delete_tenant(tenant_id)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))