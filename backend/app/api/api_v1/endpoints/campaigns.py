from fastapi import APIRouter, HTTPException
from app.services.database_service import db_service
from app.models.campaign import CampaignCreate, CampaignUpdate
from typing import List

router = APIRouter()

@router.get("/")
async def list_campaigns(tenant_id: int):
    """List all campaigns for a tenant"""
    try:
        campaigns = db_service.list_campaigns(tenant_id)
        return campaigns
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{campaign_id}")
async def get_campaign(campaign_id: int, tenant_id: int):
    """Get a specific campaign by ID"""
    try:
        campaign = db_service.get_campaign(campaign_id, tenant_id)
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        return campaign
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/")
async def create_campaign(campaign: CampaignCreate):
    """Create a new campaign with steps"""
    try:
        campaign_data = campaign.dict(exclude_unset=True)
        # Remove steps from campaign_data as they need separate handling
        steps_data = campaign_data.pop("steps", [])
        
        result = db_service.create_campaign(campaign_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        
        # Create campaign steps if provided
        campaign_id = result["id"]
        if steps_data:
            for step_data in steps_data:
                step_data["campaign_id"] = campaign_id
                step_result = db_service.create_campaign_step(step_data)
                if "error" in step_result:
                    # Rollback campaign creation if step creation fails
                    db_service.delete_campaign(campaign_id, campaign_data["tenant_id"])
                    raise HTTPException(status_code=400, detail=step_result["error"])
        
        # Return the complete campaign with steps
        return db_service.get_campaign(campaign_id, campaign_data["tenant_id"])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/{campaign_id}")
async def update_campaign(campaign_id: int, campaign: CampaignUpdate, tenant_id: int):
    """Update a campaign and its steps"""
    try:
        campaign_data = campaign.dict(exclude_unset=True)
        # Remove steps from campaign_data as they need separate handling
        steps_data = campaign_data.pop("steps", None)
        
        # Update campaign if there's data other than steps
        if campaign_data:
            result = db_service.update_campaign(campaign_id, tenant_id, campaign_data)
            if "error" in result:
                raise HTTPException(status_code=400, detail=result["error"])
        
        # Update campaign steps if provided
        if steps_data is not None:
            # First, delete existing steps
            db_service.delete_campaign_steps(campaign_id)
            # Then create new steps
            for step_data in steps_data:
                step_data["campaign_id"] = campaign_id
                step_result = db_service.create_campaign_step(step_data)
                if "error" in step_result:
                    raise HTTPException(status_code=400, detail=step_result["error"])
        
        # Return the complete campaign with steps
        return db_service.get_campaign(campaign_id, tenant_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{campaign_id}")
async def delete_campaign(campaign_id: int, tenant_id: int):
    """Delete a campaign"""
    try:
        result = db_service.delete_campaign(campaign_id, tenant_id)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return {"message": "Campaign deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))