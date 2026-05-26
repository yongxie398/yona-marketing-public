# Core AI Marketing & Sales Service - Technical Architecture

## Overview

This document outlines the technical architecture for the Core AI Marketing & Sales Service, the AI-powered backend that handles decision-making, event processing, and revenue recovery for the AI Revenue Agent for E-commerce. This service processes commerce events from various external platforms, makes AI-driven decisions, and executes revenue recovery campaigns.

## System Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                 External Commerce Platforms                 │
│         (Shopify, WooCommerce, Stripe, etc.)                │
├─────────────────────────────────────────────────────────────┤
│                    API & Orchestration                      │
├─────────────────────────────────────────────────────────────┤
│                 Core AI Service Layer                       │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────┐ │
│  │   Auth     │ │   Events   │ │ Messaging  │ │    AI    │ │
│  │            │ │ Processing │ │    Engine  │ │ Decision │ │
│  └────────────┘ └────────────┘ └────────────┘ └──────────┘ │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────┐ │
│  │ Analytics  │ │  Revenue   │ │ Template   │ │  Tenant  │ │
│  │            │ │ Attribution│ │ Management │ │  Mgmt    │ │
│  └────────────┘ └────────────┘ └────────────┘ └──────────┘ │
├─────────────────────────────────────────────────────────────┤
│                    Data & Storage Layer                     │
├─────────────────────────────────────────────────────────────┤
│                  Infrastructure & Platform                  │
└─────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

### Authentication Service
- User signup and login
- JWT token management
- Role-based access control (RBAC)
- Multi-tenancy claims

### Platform Integration Service
- Real-time event ingestion from external commerce platforms
- Platform-specific data normalization
- Event validation and authentication
- Multi-platform adapter support

### Event Processing Service
- Real-time commerce event processing
- Customer behavior analysis
- Abandonment detection (cart, product, checkout)
- Event enrichment and storage

### AI Decision Engine
- Behavior-triggered messaging decisions
- Optimal timing optimization
- Personalized content generation
- Campaign selection and management

### Messaging Service
- Multi-channel delivery (email, SMS)
- Provider adapter pattern
- Delivery guarantees and retry logic
- Open/click tracking

### Revenue Attribution Service
- Link messages to resulting purchases
- Calculate recovered revenue
- ROI and performance analytics
- Attribution reporting

### Analytics Service
- Revenue recovery metrics
- Engagement tracking
- Performance dashboards
- Customer behavior insights

## Multi-Tenancy Design

We're implementing **Shared Schema with tenant_id** for our MVP:

### Advantages
- Lower infrastructure costs
- Simpler cross-tenant analytics
- Easier migrations and maintenance

### Implementation
- All tables include `tenant_id` column
- Row-level security policies
- Strict authentication checks
- Future option for per-tenant schemas

## Data Model

### Core Tables

```sql
tenants (
  id, name, platform_type, external_store_id, webhook_secret, platform_config, created_at
)

users (
  id, tenant_id, email, role, hashed_password, created_at
)

commerce_events (
  id, tenant_id, customer_id, event_type, product_ids, cart_contents, customer_context, metadata, created_at
)

customer_behavior_profiles (
  id, customer_id, tenant_id, purchase_frequency, avg_order_value, preferred_channels, response_rate, churn_risk_score, last_activity, updated_at
)

scheduled_messages (
  id, tenant_id, customer_id, template_id, message_content, send_time, priority, status, trigger_event_id, created_at
)

revenue_attribution (
  id, message_id, order_id, revenue_amount, attribution_method, attribution_date, tenant_id
)

billing_usage (
  id, tenant_id, metric, value, recorded_at
)

products (
  id, tenant_id, external_product_id, name, price, image_url, metadata, created_at
)

orders (
  id, tenant_id, external_order_id, customer_id, total_amount, currency, status, metadata, created_at
)
```

## AI/LLM Architecture

### Two Primary Modes

1. **Generative (LLM)**
   - Personalized email content
   - Product-specific messaging
   - Brand voice consistency
   - Dynamic subject lines

2. **Behavior Analysis**
   - Customer purchase patterns
   - Abandonment risk scoring
   - Optimal send time prediction
   - Content personalization

### Cost Optimization

- **Development Tier**: Ollama/Llama3 for cost-effective development
- **Production Tier**: OpenAI GPT-4 for quality content generation
- **Model Tiering**: Smaller models for analysis, larger for content
- **Caching**: Reuse customer profiles and AI responses
- **Batching**: Group similar requests for efficiency

## API Design

### REST Endpoints

```
POST /api/v1/auth/signup
POST /api/v1/auth/login

POST /api/v1/events/shopify/checkout_abandoned
POST /api/v1/events/shopify/product_viewed
POST /api/v1/events/woocommerce/order_updated
POST /api/v1/events/stripe/payment_failed

POST /api/v1/events/process
GET /api/v1/events/{tenant_id}/timeline

POST /api/v1/ai/decide
POST /api/v1/ai/generate-content

GET /api/v1/analytics/revenue/{tenant_id}
GET /api/v1/analytics/performance/{tenant_id}
GET /api/v1/analytics/attribution/{tenant_id}
```

## Platform Integration Architecture

### External Platform Integration

The service accepts events from various commerce platforms through standardized API endpoints:

- **Shopify**: POST /api/v1/events/shopify/*
- **WooCommerce**: POST /api/v1/events/woocommerce/*
- **Stripe**: POST /api/v1/events/stripe/*
- **Other Platforms**: POST /api/v1/events/{platform}/*

### Event Processing

- Secure event validation and authentication
- Real-time event processing
- Retry mechanisms for failures
- Rate limiting to prevent over-messaging

## Scaling & Performance

### Real-time Processing
- Event queue with worker pool
- Auto-scaling based on event volume
- Sub-second processing latency

### AI Service Scaling
- Separate scaling for AI operations
- GPU resource management
- Request batching for efficiency

### Database Optimization
- Time-based partitioning for events table
- Optimized indexes for query patterns
- Connection pooling

## Security & Compliance

### Authentication
- OAuth2 with JWT tokens
- Platform-specific webhook validation
- Role-based access control

### Data Protection
- TLS everywhere
- Encryption at rest for customer data
- Field-level encryption for PII

### Compliance
- GDPR data export/deletion
- CAN-SPAM compliance
- Platform-specific privacy requirements

## Billing & Cost Management

### Metering
- Recovered revenue (primary metric)
- Messages sent
- AI tokens consumed
- Active stores

### Cost Controls
- Usage quotas per plan
- Auto-throttling to prevent overages
- Real-time usage alerts
- Revenue-aligned pricing model

## Core AI Service Deployment

### Cloud Infrastructure
- **API Service**: Render (serverless)
- **Database**: Supabase (PostgreSQL)
- **Queue**: Redis (managed)
- **Storage**: Supabase Storage
- **Monitoring**: Render Metrics + Sentry
- **AI Services**: OpenAI API / Ollama (development)

## Development Roadmap

### Phase 1: Core AI Service Foundation (3 months)
- [x] Event processing infrastructure
- [x] Multi-tenant architecture
- [x] Basic AI decision engine
- [x] Revenue attribution system
- [x] Analytics dashboard
- [ ] Advanced personalization

### Phase 2: Enhanced Intelligence (3 months)
- [ ] Advanced AI decision making
- [ ] Template management system
- [ ] Advanced personalization
- [ ] Multi-channel messaging (SMS)

### Phase 3: Platform Expansion (6 months)
- [ ] Shopify integration (via external service)
- [ ] WooCommerce integration (via external service)
- [ ] Stripe integration (via external service)
- [ ] Advanced segmentation

## Cost Optimization Strategy

### Infrastructure
- Start with free tiers (Render, Supabase)
- Use serverless for variable workloads
- Implement caching strategies

### AI Usage
- Development: Ollama/Llama3 (free/local)
- Production: Pay-per-use API calls
- Caching: Reuse customer profiles and AI responses
- Batch processing for non-critical tasks

### Multi-Tenancy
- Shared infrastructure with tenant isolation
- Revenue-aligned pricing model
- Resource quotas per tenant

## Revenue Focus

### Primary Metric
- Recovered revenue per store per month

### Supporting Metrics
- Cart recovery rate
- Revenue per message
- Time to first recovered sale
- Store retention rate