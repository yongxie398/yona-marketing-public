# Core AI Marketing & Sales Service Development Guide

## Overview

This document provides guidelines for developing the Core AI Marketing & Sales Service, the AI-powered backend that handles decision-making, event processing, and revenue recovery for the AI Revenue Agent for E-commerce. It covers the architecture patterns, development practices, and implementation details for the core service.

## Shopify App Architecture

### Service Architecture
The Core AI Marketing & Sales Service is designed as a standalone backend service:

- **Backend**: FastAPI application handling event processing, AI decision-making, and business logic
- **Frontend**: Next.js application for tenant management and analytics
- **Database**: Supabase PostgreSQL for data storage with tenant isolation
- **AI Services**: OpenAI integration for revenue recovery automation
- **Event Processing**: Real-time event ingestion from external commerce platforms

### Core Components

#### 1. Authentication Layer
- JWT-based authentication for secure access
- Multi-tenant access controls
- API key authentication for external platform events
- Session token validation for all requests

#### 2. Event Processing
- Real-time event processing from external platforms
- Event normalization and storage
- Retry mechanisms for failed deliveries
- Rate limiting and queue management

#### 3. AI Decision Engine
- AI-driven decision making for customer outreach
- Cart abandonment detection and recovery
- Product browse abandonment campaigns
- Post-purchase engagement sequences

## Shopify-Specific Implementation

### Platform Integration Configuration
```python
# Example external platform configuration
EXTERNAL_API_KEY = os.getenv('EXTERNAL_API_KEY')
API_KEY_AUTH_ENABLED = os.getenv('API_KEY_AUTH_ENABLED', 'true')
EVENT_PROCESSING_TIMEOUT = int(os.getenv('EVENT_PROCESSING_TIMEOUT', '30'))
DEFAULT_PLATFORM_ADAPTER = os.getenv('DEFAULT_PLATFORM_ADAPTER', 'generic')
```

### Event Processing Flow
1. Receive event from external commerce platform
2. Validate API key authentication
3. Normalize event data to internal schema
4. Process through AI decision engine

### Event Ingestion
```python
# Example event types supported
event_types = [
    'customer/created',
    'customer/updated', 
    'order/created',
    'order/paid',
    'checkout/started',
    'checkout/updated',
    'product/created',
    'product/updated'
]
```

## Frontend Integration

### Tenant Management Interface
The frontend provides a comprehensive interface for tenant management and analytics:

```javascript
// Initialize tenant management interface
import { createApp } from '@shopify/app-bridge';
import { Redirect } from '@shopify/app-bridge/actions';

const app = createApp({
  apiKey: process.env.NEXT_PUBLIC_API_KEY,
  tenantId: tenantId,
  forceRedirect: true,
});
```

### UI Components
- Revenue Analytics Dashboard
- Abandonment Campaign Management
- Customer Segmentation Tools
- AI Settings and Configuration
- Template Management Interface

## Data Model Adjustments

### Core Service Tables
```sql
-- Platform integrations table
CREATE TABLE platform_integrations (
  id SERIAL PRIMARY KEY,
  tenant_id INTEGER NOT NULL REFERENCES tenants(id),
  platform_name VARCHAR(100) NOT NULL,
  external_id VARCHAR(255) NOT NULL,
  api_key VARCHAR(255),
  webhook_secret VARCHAR(255),
  integration_config JSONB,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Commerce events (for revenue attribution)
CREATE TABLE commerce_events (
  id SERIAL PRIMARY KEY,
  tenant_id INTEGER NOT NULL REFERENCES tenants(id),
  external_event_id VARCHAR(100) NOT NULL,
  platform_name VARCHAR(100) NOT NULL,
  customer_id VARCHAR(255),
  event_type VARCHAR(100) NOT NULL,
  event_data JSONB,
  processed_at TIMESTAMP WITH TIME ZONE,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  UNIQUE(external_event_id, platform_name)
);

-- Customer behavior profiles (for personalization)
CREATE TABLE customer_behavior_profiles (
  id SERIAL PRIMARY KEY,
  tenant_id INTEGER NOT NULL REFERENCES tenants(id),
  customer_id VARCHAR(255) NOT NULL,
  purchase_frequency INTEGER,
  avg_order_value DECIMAL(10,2),
  preferred_channels JSONB,
  response_rate DECIMAL(5,2),
  churn_risk_score DECIMAL(5,2),
  last_activity TIMESTAMP WITH TIME ZONE,
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  UNIQUE(customer_id, tenant_id)
);
```

## External Platform API Usage

### Event Processing
- Real-time event ingestion from external platforms
- Event normalization and validation
- Multi-platform adapter support
- Rate limiting and throttling
- Error handling and retry mechanisms

### API Rate Limits
- Implement custom rate limiting for event processing
- Queue high-volume events for processing
- Monitor and alert on usage patterns
- Batch operations where possible

## Billing Integration

### Tenant Quotas and Plans
```python
# Example quota management
plan_quotas = {
    "starter": {"events_per_month": 10000, "ai_credits": 1000},
    "growth": {"events_per_month": 50000, "ai_credits": 5000},
    "business": {"events_per_month": 200000, "ai_credits": 20000}
}
```

### Pricing Model
- Tiered subscription plans based on usage
- Revenue share: 3% of recovered revenue
- Usage-based: Additional fees for high-volume tenants

## Service Requirements

### Tenant Onboarding
- Complete tenant setup and configuration
- Provide API documentation and integration guides
- Include privacy policy and terms of service
- Pass security compliance checks

### Service Requirements
- Follow SaaS development standards
- Implement proper error handling
- Provide clear user documentation
- Ensure responsive design for all devices

## Development Workflow

### Local Development
1. Set up the development environment:
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Start the development servers:
   ```bash
   # Backend
   uvicorn app.main:app --reload
   
   # Frontend
   cd frontend
   npm install
   npm run dev
   ```

3. Use local PostgreSQL for development

### Testing Strategy
- Unit tests for core business logic
- Integration tests for API endpoints
- End-to-end tests for user workflows
- Security testing for authentication and data handling

## Deployment Process

### Core AI Service Deployment
1. Deploy backend API to cloud platform
2. Configure database and environment variables
3. Deploy frontend to static hosting
4. Set up monitoring and alerts

### Infrastructure Deployment
- Backend: Deploy to Render or similar platform
- Database: Supabase PostgreSQL
- Frontend: Static hosting (Vercel, Netlify, or Render)
- CDN: For static assets

## Monitoring and Analytics

### Service-Specific Metrics
- Tenant onboarding rate
- Tenant retention and churn
- Revenue recovery per tenant
- API usage and performance
- Event processing success rates

### Error Monitoring
- API error tracking
- Event processing failure monitoring
- Authentication error logging
- Performance monitoring

## Troubleshooting

### Common Issues
1. **Event Processing Failures**: Check API key validation and server response times
2. **Authentication Problems**: Verify API credentials and JWT tokens
3. **Database Connection Issues**: Check connection strings and pooling configuration
4. **Rate Limiting**: Implement proper queuing and retry logic

### Diagnostic Tools
- Application logs for event processing
- Database monitoring for performance issues
- API analytics for usage patterns
- Server logs for backend issues

This guide provides the foundation for developing a successful Core AI Marketing & Sales Service that processes commerce events from various platforms while delivering powerful revenue recovery capabilities to tenants.