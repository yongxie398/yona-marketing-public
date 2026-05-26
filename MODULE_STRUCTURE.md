# Module Structure Documentation

## Overview
This document describes the functional module organization of the Yona Marketing backend codebase, aligned with the PRD-compliant database schema.

## Module Organization

### 1. Models Directory (`app/models/`)
Organized by functional domains:

#### `multitenancy.py` - Multi-tenancy Module
- **Purpose**: Handles tenant and store management
- **Models**: Tenant*, Store*
- **Key Features**: 
  - Tenant creation and management
  - Store registration and configuration
  - Platform integration (Shopify, etc.)

#### `customer.py` - Customer Management Module
- **Purpose**: Customer data and lifecycle management
- **Models**: Customer*
- **Key Features**:
  - Customer profile management
  - Marketing preference tracking
  - External ID mapping

#### `catalog.py` - Catalog and Order Management Module
- **Purpose**: Product catalog and order processing
- **Models**: Product*, Order*
- **Key Features**:
  - Product information management
  - Pricing and margin tracking
  - Order processing and fulfillment

#### `event.py` - Event Processing Module
- **Purpose**: Behavioral event tracking and processing
- **Models**: Event*
- **Key Features**:
  - Real-time event ingestion
  - Payload flexibility for evolving data
  - Event type categorization

#### `ai_engine.py` - AI Decision Engine Module
- **Purpose**: AI-powered decision making and context management
- **Models**: AIContext*, AIDecision*, FatigueState*
- **Key Features**:
  - AI context creation and storage
  - Decision generation and tracking
  - Messaging fatigue prevention
  - Campaign type classification

#### `communication.py` - Communication Module
- **Purpose**: Message creation and delivery management
- **Models**: Message*, ContentTemplate*
- **Key Features**:
  - Multi-channel messaging support
  - Content template management
  - Delivery status tracking

#### `analytics.py` - Analytics and Attribution Module
- **Purpose**: Revenue attribution and analytics reporting
- **Models**: RevenueAttribution*, Analytics*, Response models
- **Key Features**:
  - Revenue attribution tracking
  - Performance metrics collection
  - API response formatting

#### `__init__.py` - Main Models Module
- **Purpose**: Central import point for all models
- **Features**: Easy access to all model classes

### 2. Services Directory (`app/services/`)
Organized by functional domains:

#### `multitenancy_service.py` - Multi-tenancy Service
- **Purpose**: Business logic for tenant and store operations
- **Classes**: TenantService, StoreService
- **Key Methods**:
  - `create_tenant()`, `get_tenant()`
  - `create_store()`, `get_store()`

#### `database_service.py` - Core Database Service
- **Purpose**: Low-level database operations and health monitoring
- **Class**: DatabaseService
- **Key Methods**:
  - Customer operations
  - Event processing
  - AI context/decision management
  - Fatigue state handling
  - Health checks

### 3. API Endpoints (`app/api/api_v1/endpoints/`)
#### `system_prd.py` - PRD System Endpoints
- **Purpose**: PRD-compliant API endpoints
- **Prefix**: `/prd`
- **Endpoints**:
  - Tenant management (`/tenants`)
  - Store management (`/stores`)
  - Customer operations (`/customers`)
  - Event processing (`/events`)
  - AI operations (`/ai-contexts`, `/ai-decisions`)
  - Fatigue management (`/fatigue-state`)
  - System monitoring (`/health`, `/database-status`, `/analytics`)

## Benefits of Modular Organization

### 1. **Clear Separation of Concerns**
- Each module has a single, well-defined responsibility
- Easy to understand and maintain individual components

### 2. **Scalability**
- Modules can be developed and deployed independently
- Easy to add new functional areas without disrupting existing code

### 3. **Reusability**
- Shared models and services can be imported across modules
- Common patterns are centralized and standardized

### 4. **Testability**
- Each module can be tested in isolation
- Mocking dependencies becomes straightforward

### 5. **Team Collaboration**
- Different teams can work on different modules simultaneously
- Reduced merge conflicts and coordination overhead

## Migration Strategy

### Phase 1: Module Creation (Complete)
- ✅ Created functional model modules
- ✅ Created service modules
- ✅ Updated API endpoints

### Phase 2: Integration Testing
- Validate inter-module communication
- Test data flow between services
- Verify API contract compliance

### Phase 3: Legacy Cleanup
- Remove redundant/obsolete code
- Update documentation
- Finalize module boundaries

### Phase 4: Performance Optimization
- Implement caching strategies
- Optimize database queries
- Add monitoring and alerting

## Future Expansion Areas

### Planned Modules
1. **Authentication Module** - User authentication and authorization
2. **Billing Module** - Subscription and billing management
3. **Notification Module** - Email/SMS notification services
4. **Reporting Module** - Advanced analytics and reporting
5. **Integration Module** - Third-party service integrations

This modular structure provides a solid foundation for building a scalable, maintainable SaaS application that aligns with the PRD requirements.