# AI Models Module
# Handles AI-specific data models for content generation and processing

from pydantic import BaseModel
from typing import Dict, Optional

class AIGenerationRequest(BaseModel):
    """
    Request model for AI content generation
    """
    template_id: Optional[int] = None  # Deprecated, kept for backward compatibility
    campaign_type: Optional[str] = None  # New field to specify template by campaign type
    variables: Dict[str, str]
    llm_tier: Optional[str] = "dev"  # "dev" for cost-effective, "prod" for quality


class AIGenerationResponse(BaseModel):
    """
    Response model for AI content generation
    """
    content: str
    token_usage: int
    model_used: str
    processing_time: float
    prompt: Optional[str] = None

    model_config = {
        "protected_namespaces": ()
    }