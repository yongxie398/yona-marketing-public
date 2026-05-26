# API Configuration Guide

## Overview
This document describes the API configuration structure and how endpoints are organized in the Yona Marketing backend, aligned with the PRD-compliant database schema.

## Configuration Architecture

### Core Components

#### 1. `api_config.py` - API Configuration Definitions
Located: `backend/app/core/api_config.py`

Defines the structure and metadata for all API endpoints:
- Endpoint methods, paths, and tags
- Authentication requirements
- Response model specifications
- Module organization

#### 2. `dynamic_router.py` - Dynamic Route Generation
Located: `backend/app/api/api_v1/dynamic_router.py`

Creates API endpoints dynamically based on configuration:
- Automatically generates routes from config
- Implements standard response handling
- Integrates with service layers
- Provides API specification endpoint

#### 3. `api.py` - Main API Router
Located: `backend/app/api/api_v1/api.py`

Main entry point that combines:
- Legacy endpoints (deprecated)
- PRD-compliant modular endpoints
- Health check and monitoring endpoints

## Module Organization

### PRD-Compliant Modules

| Module | Prefix | Description | Status |
|--------|--------|-------------|---------|
| `system` | `/system` | Health checks, config, analytics | ✅ Active |
| `tenants` | `/tenants` | Tenant management | ✅ Active |
| `stores` | `/stores` | Store management | ✅ Active |
| `customers` | `/customers` | Customer data | ✅ Active |
| `events` | `/events` | Event processing | ✅ Active |
| `ai_engine` | `/ai` | AI decisions, fatigue | ✅ Active |
| `communication` | `/messages` | Messaging | ✅ Active |
| `catalog` | `/catalog` | Products, orders | ✅ Active |
| `analytics` | `/analytics` | Revenue attribution | ✅ Active |

### Legacy Modules (Deprecated)
These will be removed in future versions:
- `/auth` - Authentication
- `/users` - User management  
- `/templates` - Content templates
- `/campaigns` - Campaign management
- `/leads` - Lead management
- `/contacts` - Contact management

## Endpoint Patterns

### Standard Response Format
All PRD endpoints follow consistent response patterns:

```python
# Success Response
{
    "success": true,
    "message": "Operation completed successfully",
    "data": { /* response data */ }
}

# Error Response  
{
    "success": false,
    "error": "Error description",
    "details": "Additional error details"
}
```

### Authentication
PRD endpoints require proper tenant/store context and may require:
- API keys for service-to-service communication
- JWT tokens for user authentication
- Tenant ID headers for multi-tenancy

### Resource Operations
Standard CRUD operations are supported:
- `POST /{resource}` - Create new resource
- `GET /{resource}/{id}` - Get resource by ID
- `PUT /{resource}/{id}` - Update resource
- `DELETE /{resource}/{id}` - Delete resource

## Configuration Management

### Adding New Endpoints
1. Define endpoint in `api_config.py`:
```python
APIEndpointConfig(
    method="POST",
    path="/new-resource",
    tags=["new-module"],
    description="Create new resource",
    response_model="NewResource",
    requires_auth=True
)
```

2. Add implementation in `dynamic_router.py`:
```python
@api_router.post("/new-resource", response_model=NewResource)
async def create_new_resource(resource: NewResourceCreate):
    # Implementation here
    pass
```

### Module Lifecycle
1. **Development**: New modules in PRD structure
2. **Active**: Full production support
3. **Deprecated**: Legacy modules marked for removal
4. **Removed**: Completely eliminated from codebase

## Monitoring and Documentation

### API Specification Endpoint
`GET /api-spec` returns complete API documentation:
```json
{
    "api_version": "v1",
    "base_path": "/api/v1", 
    "modules": [...],
    "total_endpoints": 25
}
```

### Health Monitoring
- `GET /system/health` - Basic health check
- `GET /system/database-status` - Database connectivity and schema status
- `GET /system/config` - System configuration information

## Migration Strategy

### For Client Applications
1. **Immediate**: Continue using existing endpoints
2. **Short-term**: Begin migrating to PRD endpoints under root paths
3. **Long-term**: Update to use modular PRD structure
4. **Future**: Legacy endpoints will be disabled

### Version Management
- Current: v1 with mixed legacy/PRD endpoints
- Next: v2 with PRD-only endpoints
- Future: v3 with enhanced features

This configuration provides a clean migration path from legacy systems to the PRD-compliant architecture while maintaining backward compatibility during the transition period.