from fastapi import APIRouter, HTTPException
from app.services.database_service import db_service
from app.models.lead import LeadCreate, LeadUpdate
from typing import List

router = APIRouter()

@router.get("/")
async def list_leads(tenant_id: int):
    """List all leads for a tenant"""
    try:
        leads = db_service.list_leads(tenant_id)
        return leads
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{lead_id}")
async def get_lead(lead_id: int, tenant_id: int):
    """Get a specific lead by ID"""
    try:
        lead = db_service.get_lead(lead_id, tenant_id)
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        return lead
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/")
async def create_lead(lead: LeadCreate):
    """Create a new lead"""
    try:
        lead_data = lead.dict()
        result = db_service.create_lead(lead_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/{lead_id}")
async def update_lead(lead_id: int, lead: LeadUpdate, tenant_id: int):
    """Update a lead"""
    try:
        lead_data = lead.dict(exclude_unset=True)
        result = db_service.update_lead(lead_id, tenant_id, lead_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{lead_id}")
async def delete_lead(lead_id: int, tenant_id: int):
    """Delete a lead"""
    try:
        result = db_service.delete_lead(lead_id, tenant_id)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return {"message": "Lead deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))