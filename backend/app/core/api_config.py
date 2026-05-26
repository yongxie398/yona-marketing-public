# API Configuration Module
# Centralized API configuration for PRD-compliant endpoints

from pydantic import BaseModel
from typing import List, Dict, Optional
from datetime import datetime

class APIEndpointConfig(BaseModel):
    """Configuration for individual API endpoints"""
    method: str
    path: str
    tags: List[str]
    description: Optional[str] = None
    response_model: Optional[str] = None
    requires_auth: bool = False

class APIModuleConfig(BaseModel):
    """Configuration for API modules"""
    name: str
    prefix: str
    description: str
    endpoints: List[APIEndpointConfig]
    enabled: bool = True

class APIVersionConfig(BaseModel):
    """Configuration for API versions"""
    version: str
    base_path: str
    modules: List[APIModuleConfig]
    default_response_models: Dict[str, str]

# PRD-compliant API configuration
PRD_API_CONFIG = APIVersionConfig(
    version="v1",
    base_path="/api/v1",
    default_response_models={
        "success": "SuccessResponse",
        "error": "ErrorResponse",
        "list": "ListResponse"
    },
    modules=[
        APIModuleConfig(
            name="system",
            prefix="/system",
            description="System monitoring and health checks",
            endpoints=[
                APIEndpointConfig(
                    method="GET",
                    path="/health",
                    tags=["system"],
                    description="Health check endpoint",
                    response_model="SuccessResponse"
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/database-status",
                    tags=["system"],
                    description="Database connection and schema status",
                    response_model="DatabaseStatus"
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/config",
                    tags=["system"],
                    description="System configuration information",
                    response_model="dict"
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/analytics/overview",
                    tags=["system", "analytics"],
                    description="Analytics overview metrics",
                    response_model="AnalyticsOverview"
                )
            ]
        ),
        APIModuleConfig(
            name="tenants",
            prefix="/tenants",
            description="Tenant management for multi-tenancy",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/",
                    tags=["tenants"],
                    description="Create a new tenant",
                    response_model="Tenant",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/{tenant_id}",
                    tags=["tenants"],
                    description="Get tenant by ID",
                    response_model="Tenant",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="stores",
            prefix="/stores",
            description="Store management within tenants",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/",
                    tags=["stores"],
                    description="Create a new store",
                    response_model="Store",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/{store_id}",
                    tags=["stores"],
                    description="Get store by ID",
                    response_model="Store",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="customers",
            prefix="/customers",
            description="Customer data management",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/",
                    tags=["customers"],
                    description="Create a new customer",
                    response_model="Customer",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/{customer_id}",
                    tags=["customers"],
                    description="Get customer by ID",
                    response_model="Customer",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="events",
            prefix="/events",
            description="Behavioral event processing",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/",
                    tags=["events"],
                    description="Create a new event",
                    response_model="Event",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="shops",
            prefix="/shops",
            description="Shop registration and management",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/register",
                    tags=["shops"],
                    description="Register a new shop",
                    response_model="Store",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="ai_engine",
            prefix="/ai",
            description="AI decision engine operations",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/contexts",
                    tags=["ai-engine"],
                    description="Create AI context",
                    response_model="AIContext",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="POST",
                    path="/decisions",
                    tags=["ai-engine"],
                    description="Create AI decision",
                    response_model="AIDecision",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="communication",
            prefix="/messages",
            description="Communication and messaging",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/",
                    tags=["communication"],
                    description="Create message",
                    response_model="Message",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="POST",
                    path="/send",
                    tags=["communication"],
                    description="Send a message",
                    response_model="Message",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="catalog",
            prefix="/catalog",
            description="Product catalog and order management",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/products",
                    tags=["catalog"],
                    description="Create product",
                    response_model="Product",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="POST",
                    path="/orders",
                    tags=["catalog"],
                    description="Create order",
                    response_model="Order",
                    requires_auth=True
                )
            ]
        ),
        APIModuleConfig(
            name="analytics",
            prefix="/analytics",
            description="Revenue attribution and analytics",
            endpoints=[
                APIEndpointConfig(
                    method="POST",
                    path="/revenue-attribution",
                    tags=["analytics"],
                    description="Create revenue attribution",
                    response_model="RevenueAttribution",
                    requires_auth=True
                ),
                APIEndpointConfig(
                    method="GET",
                    path="/revenue/{storeId}",
                    tags=["analytics"],
                    description="Get revenue analytics for a specific store",
                    response_model="dict",
                    requires_auth=True
                )
            ]
        )
    ]
)

# Legacy API configuration (for backward compatibility)
LEGACY_API_CONFIG = APIVersionConfig(
    version="v1",
    base_path="/api/v1",
    default_response_models={
        "success": "dict",
        "error": "dict"
    },
    modules=[
        APIModuleConfig(
            name="auth",
            prefix="/auth",
            description="Legacy authentication endpoints",
            endpoints=[
                APIEndpointConfig(method="POST", path="/signup", tags=["auth"]),
                APIEndpointConfig(method="POST", path="/login", tags=["auth"])
            ],
            enabled=False  # Marked for deprecation
        ),
        APIModuleConfig(
            name="legacy_campaigns",
            prefix="/campaigns",
            description="Legacy campaign management",
            endpoints=[
                APIEndpointConfig(method="GET", path="/", tags=["campaigns"]),
                APIEndpointConfig(method="POST", path="/", tags=["campaigns"])
            ],
            enabled=False  # Marked for deprecation
        )
    ]
)

class APIConfigManager:
    """Manages API configuration and routing"""
    
    @staticmethod
    def get_prd_endpoints() -> List[APIEndpointConfig]:
        """Get all PRD-compliant endpoints"""
        endpoints = []
        for module in PRD_API_CONFIG.modules:
            if module.enabled:
                endpoints.extend(module.endpoints)
        return endpoints
    
    @staticmethod
    def get_module_endpoints(module_name: str) -> List[APIEndpointConfig]:
        """Get endpoints for a specific module"""
        for module in PRD_API_CONFIG.modules:
            if module.name == module_name and module.enabled:
                return module.endpoints
        return []
    
    @staticmethod
    def get_endpoint_by_path(path: str) -> Optional[APIEndpointConfig]:
        """Find endpoint configuration by path"""
        for module in PRD_API_CONFIG.modules:
            if module.enabled:
                for endpoint in module.endpoints:
                    if endpoint.path == path:
                        return endpoint
        return None
    
    @staticmethod
    def is_prd_endpoint(path: str) -> bool:
        """Check if path belongs to PRD endpoints"""
        return any(endpoint.path == path 
                  for module in PRD_API_CONFIG.modules 
                  if module.enabled
                  for endpoint in module.endpoints)