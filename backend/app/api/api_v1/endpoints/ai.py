from fastapi import APIRouter, HTTPException, Depends
from app.services.ai_service import ai_service
from app.models.ai import AIGenerationRequest
from app.api.api_v1.endpoints.auth import verify_api_key
from app.services.platform_safety_service import PlatformSafetyService

router = APIRouter()

@router.post("/generate")
async def generate_content(
    request: AIGenerationRequest, 
    tenant_id: int,
    api_key_valid: bool = Depends(verify_api_key)
):
    """Generate AI content using a prompt template"""
    if await PlatformSafetyService.is_system_paused():
        raise HTTPException(status_code=503, detail="AI generation is currently paused platform-wide")
    try:
        result = await ai_service.generate_content(request, tenant_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))