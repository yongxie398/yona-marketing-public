from fastapi import APIRouter, HTTPException
from app.services.database_service import db_service
from app.services.supabase_service import supabase_service
from app.core.config import settings

router = APIRouter()

@router.get("/health")
async def health_check():
    """Basic health check endpoint"""
    return {"status": "ok", "message": "Yona Marketing API is running"}

@router.get("/config")
async def get_config():
    """Get current configuration information"""
    return {
        "project_name": settings.PROJECT_NAME,
        "api_version": settings.API_V1_STR,
        "use_supabase": settings.USE_SUPABASE,
        "default_llm_tier": settings.DEFAULT_LLM_TIER,
        "dev_llm_provider": settings.DEV_LLM_PROVIDER,
        "dev_llm_model": settings.DEV_LLM_MODEL,
        "prod_llm_provider": settings.PROD_LLM_PROVIDER,
        "prod_llm_model": settings.PROD_LLM_MODEL,
        "gemini_model": settings.GEMINI_MODEL,
        "prod_gemini_model": settings.PROD_GEMINI_MODEL
    }

@router.get("/database-status")
async def get_database_status():
    """Get database connection status"""
    db_service.initialize()  # Ensure DB service is initialized
    
    status = {
        "initialized": db_service.initialized,
        "storage_type": getattr(db_service, 'storage_type', 'unknown')
    }
    
    # Add Supabase-specific information if using Supabase
    if settings.USE_SUPABASE:
        status["supabase_available"] = supabase_service.is_available()
        if supabase_service.is_available():
            status["supabase_project_url"] = supabase_service.get_project_url()
    
    return status

@router.get("/supabase-info")
async def get_supabase_info():
    """Get Supabase configuration information"""
    if not settings.SUPABASE_URL:
        return {
            "status": "not_configured",
            "message": "Supabase URL not configured. Please set SUPABASE_URL environment variable."
        }
    
    if not settings.SUPABASE_KEY:
        return {
            "status": "not_configured",
            "message": "Supabase KEY not configured. Please set SUPABASE_KEY environment variable."
        }
    
    supabase_service.initialize()
    
    return {
        "status": "configured" if supabase_service.is_available() else "unavailable",
        "project_url": settings.SUPABASE_URL,
        "client_initialized": supabase_service.initialized
    }

@router.get("/analytics/overview")
async def get_analytics_overview(tenant_id: int):
    """Get overview analytics for a tenant"""
    try:
        # Get campaign statistics
        campaigns = db_service.list_campaigns(tenant_id)
        total_campaigns = len(campaigns)
        
        # Get lead statistics
        leads = db_service.list_leads(tenant_id)
        total_leads = len(leads)
        
        # Get message statistics
        messages = db_service.list_messages(tenant_id)
        total_messages = len(messages)
        
        # Count sent vs pending messages
        sent_messages = len([m for m in messages if m.get("status") == "sent"])
        pending_messages = len([m for m in messages if m.get("status") == "pending"])
        failed_messages = len([m for m in messages if m.get("status") == "failed"])
        
        # Get contact statistics
        contacts = db_service.list_contacts(tenant_id)
        total_contacts = len(contacts)
        
        return {
            "campaigns": {
                "total": total_campaigns
            },
            "leads": {
                "total": total_leads
            },
            "contacts": {
                "total": total_contacts
            },
            "messages": {
                "total": total_messages,
                "sent": sent_messages,
                "pending": pending_messages,
                "failed": failed_messages
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analytics/campaigns")
async def get_campaign_analytics(tenant_id: int):
    """Get detailed campaign analytics for a tenant"""
    try:
        campaigns = db_service.list_campaigns(tenant_id)
        campaign_stats = []
        
        for campaign in campaigns:
            # Note: sequence_enrollments feature has been removed
            # Campaign stats now show basic campaign info only
            campaign_stats.append({
                "id": campaign['id'],
                "name": campaign['name'],
                "status": campaign['status'],
                "created_at": campaign['created_at'],
                "enrollments": {
                    "total": 0,
                    "active": 0,
                    "completed": 0,
                    "paused": 0,
                    "note": "Sequence enrollments feature deprecated"
                }
            })
        
        return campaign_stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))