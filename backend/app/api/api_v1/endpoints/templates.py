from fastapi import APIRouter, HTTPException
from app.services.messaging_service import messaging_service
from app.models.campaign import TemplateCreate, TemplateUpdate
from app.models.ai import PromptTemplateCreate, PromptTemplateUpdate
from typing import List, Dict, Any

router = APIRouter()

@router.post("/")
async def create_template(template: TemplateCreate):
    """Create a new message template"""
    try:
        template_data = template.dict()
        result = messaging_service.create_template(template_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/prompt-templates")
async def create_prompt_template(template: PromptTemplateCreate):
    """Create a new prompt template"""
    try:
        template_data = template.dict()
        result = messaging_service.create_prompt_template(template_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




@router.get("/")
async def list_templates(tenant_id: int):
    """List all templates for a tenant"""
    try:
        result = messaging_service.db.list_templates(tenant_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/prompt-templates")
async def list_prompt_templates(tenant_id: int):
    """List all prompt templates for a tenant"""
    try:
        result = messaging_service.db.list_prompt_templates(tenant_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




@router.get("/{template_id}")
async def get_template(template_id: int, tenant_id: int):
    """Get a template by ID"""
    try:
        result = messaging_service.get_template(template_id, tenant_id)
        if not result:
            raise HTTPException(status_code=404, detail="Template not found")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/prompt-templates/{template_id}")
async def get_prompt_template(template_id: int, tenant_id: int):
    """Get a prompt template by ID"""
    try:
        # Map template_id to campaign_type for the new API
        template_map = {
            1: "cart_abandonment",
            2: "browse_abandonment", 
            3: "post_purchase",
            4: "re_engagement"
        }
        campaign_type = template_map.get(template_id)
        
        if not campaign_type:
            raise HTTPException(status_code=404, detail="Prompt template not found")
            
        result = messaging_service.get_prompt_template(campaign_type, tenant_id)
        if not result:
            raise HTTPException(status_code=404, detail="Prompt template not found")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




@router.put("/{template_id}")
async def update_template(template_id: int, template: TemplateUpdate, tenant_id: int):
    """Update a template"""
    try:
        template_data = template.dict(exclude_unset=True)
        result = messaging_service.update_template(template_id, tenant_id, template_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/prompt-templates/{template_id}")
async def update_prompt_template(template_id: int, template: PromptTemplateUpdate, tenant_id: int):
    """Update a prompt template"""
    try:
        template_data = template.dict(exclude_unset=True)
        result = messaging_service.update_prompt_template(template_id, tenant_id, template_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




@router.delete("/{template_id}")
async def delete_template(template_id: int, tenant_id: int):
    """Delete a template"""
    try:
        result = messaging_service.delete_template(template_id, tenant_id)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return {"message": "Template deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/prompt-templates/{template_id}")
async def delete_prompt_template(template_id: int, tenant_id: int):
    """Delete a prompt template"""
    try:
        result = messaging_service.delete_prompt_template(template_id, tenant_id)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return {"message": "Prompt template deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


