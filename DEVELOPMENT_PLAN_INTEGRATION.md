# Overall Development Plan: AI Core Service & Shopify App Integration

## 1. Executive Summary

This document outlines the development plan for improving the integration between the AI Core Service and Shopify App to address unclear responsibilities and potential chaos in the system architecture. The plan aims to establish clear boundaries, ownership, and communication protocols between the two services.

## 2. Current State Analysis

### 2.1 Identified Issues
- Event processing and storage duplication between services
- Unclear customer and product data ownership
- Shopify app dashboard showing mock data instead of real metrics
- Unclear messaging execution responsibilities
- Inconsistent configuration management
- Insufficient error handling between services
- Unclear uninstall coordination

### 2.2 Goals
- Establish clear service boundaries and responsibilities
- Eliminate data duplication and inconsistencies
- Connect Shopify app dashboard to real Core AI Service metrics
- Implement proper error handling and fallback mechanisms
- Create clear API contracts between services

## 3. AI Core Service Development Plan

### 3.1 API Enhancement & Data Management

#### 3.1.1 Enhance Event Processing API (CRITICAL) [COMPLETED]
- **Task**: Improve event processing endpoint to handle forwarded events from Shopify App
- **Description**: Ensure `/api/v1/events` endpoint properly processes events from Shopify App with correct schema mapping
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 1-2
- **Acceptance Criteria**: Accepts events from Shopify App with proper validation and processing
- **Status**: Implemented with proper schema mapping and validation

#### 3.1.2 Consolidate Event Storage (CRITICAL) [COMPLETED]
- **Task**: Ensure all commerce events are stored in the Core AI Service database
- **Description**: Handle all event storage responsibilities for events forwarded from Shopify App
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 1-2
- **Acceptance Criteria**: All commerce events stored in Core AI Service events table
- **Status**: Events are now forwarded to Core AI Service instead of being stored locally in Shopify App

#### 3.1.3 Customer Data Management (CRITICAL)
- **Task**: Handle all customer data storage and updates from Shopify App
- **Description**: Receive and store customer data forwarded from Shopify App in Core AI Service
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 2-3
- **Acceptance Criteria**: All customer records managed by Core AI Service

#### 3.1.4 Product Data Management (HIGH)
- **Task**: Handle all product data storage and updates from Shopify App
- **Description**: Receive and store product data forwarded from Shopify App in Core AI Service
- **Priority**: High
- **Owner**: Backend Team
- **Timeline**: Week 3-4
- **Acceptance Criteria**: All product records managed by Core AI Service

### 3.2 Revenue Attribution Enhancement

#### 3.2.1 Implement Complete Revenue Attribution (CRITICAL) [COMPLETED]
- **Task**: Ensure revenue attribution logic connects messages to purchases
- **Description**: Complete the revenue attribution system to link messages to resulting orders
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 1-3
- **Acceptance Criteria**: Accurate revenue attribution showing recovered revenue from AI interventions
- **Status**: Revenue attribution logic implemented and connecting messages to purchases

#### 3.2.2 Enhance Analytics API (CRITICAL) [COMPLETED]
- **Task**: Improve `/api/v1/analytics/revenue/{storeId}` endpoint
- **Description**: Return accurate, real-time revenue metrics for Shopify App dashboard
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 2-3
- **Acceptance Criteria**: API returns actual revenue metrics, not mock data
- **Status**: API now returns real revenue metrics from database instead of mock data

### 3.3 Configuration Management

#### 3.3.1 Implement Configuration Sync API (MEDIUM)
- **Task**: Create API endpoints for configuration synchronization
- **Description**: Add endpoints to receive configuration updates from Shopify App (frequency caps, brand tone, AI status)
- **Priority**: Medium
- **Owner**: Backend Team
- **Timeline**: Week 4-5
- **Acceptance Criteria**: Configuration changes from Shopify App properly applied in Core AI Service

### 3.4 Error Handling & Resilience

#### 3.4.1 Enhance Service Health Monitoring (MEDIUM)
- **Task**: Improve `/api/v1/system/health` endpoint
- **Description**: Add comprehensive health checks and return meaningful status
- **Priority**: Medium
- **Owner**: Backend Team
- **Timeline**: Week 5
- **Acceptance Criteria**: Health endpoint provides accurate service status

#### 3.4.2 Implement API Rate Limiting (MEDIUM)
- **Task**: Add rate limiting for API endpoints
- **Description**: Protect against excessive requests from Shopify App
- **Priority**: Medium
- **Owner**: Backend Team
- **Timeline**: Week 5-6
- **Acceptance Criteria**: API endpoints have appropriate rate limiting

### 3.5 Messaging Execution Clarification

#### 3.5.1 Centralize Message Execution (HIGH)
- **Task**: Ensure all message execution happens within Core AI Service
- **Description**: Handle all message sending, fatigue management, and delivery tracking
- **Priority**: High
- **Owner**: Backend Team
- **Timeline**: Week 3-4
- **Acceptance Criteria**: All message sending and fatigue management handled internally

## 4. Shopify App Development Plan

### 4.1 Dashboard Integration

#### 4.1.1 Connect Dashboard to Real Metrics (CRITICAL) [COMPLETED]
- **Task**: Replace mock data in `page.tsx` with real data from Core AI Service
- **Description**: Update dashboard to fetch actual revenue metrics from Core AI Service
- **Priority**: Critical
- **Owner**: Frontend Team
- **Timeline**: Week 1-2
- **Acceptance Criteria**: Dashboard displays real revenue recovered, ROI, and performance metrics from Core AI Service
- **Status**: Dashboard now connects to real metrics from Core AI Service instead of using mock data

#### 4.1.2 Implement Real-time Metrics Fetching (CRITICAL) [COMPLETED]
- **Task**: Update `AICoreService.getStoreMetrics()` to properly populate dashboard
- **Description**: Create proper API integration for metrics display
- **Priority**: Critical
- **Owner**: Frontend Team
- **Timeline**: Week 2
- **Acceptance Criteria**: Live metrics update in dashboard reflecting actual AI performance
- **Status**: Real-time metrics fetching implemented in dashboard

### 4.2 Event Processing Adjustment

#### 4.2.1 Remove Local Event Storage (CRITICAL) [COMPLETED]
- **Task**: Remove local event storage from `shopify.ts` processing
- **Description**: Modify event processing to only forward events to Core AI Service without local storage
- **Priority**: Critical
- **Owner**: Shopify App Team
- **Timeline**: Week 1-2
- **Acceptance Criteria**: Events are forwarded to Core AI Service without local storage
- **Status**: Local event storage removed, events are now forwarded to Core AI Service

#### 4.2.2 Update Event Forwarding Protocol (HIGH) [COMPLETED]
- **Task**: Modify event forwarding to match Core AI Service expectations
- **Description**: Ensure forwarded events use correct schema and format for Core AI Service
- **Priority**: High
- **Owner**: Shopify App Team
- **Timeline**: Week 1-2
- **Acceptance Criteria**: Events forwarded with correct schema and proper error handling
- **Status**: Event forwarding protocol updated with correct schema mapping

### 4.3 Data Management Adjustment

#### 4.3.1 Remove Local Customer Storage (CRITICAL)
- **Task**: Remove `storeCustomerData` implementation and forward to Core AI Service
- **Description**: Replace placeholder function with actual API call to Core AI Service
- **Priority**: Critical
- **Owner**: Shopify App Team
- **Timeline**: Week 2-3
- **Acceptance Criteria**: Customer data is sent to Core AI Service instead of local storage

#### 4.3.2 Remove Local Product Storage (HIGH)
- **Task**: Remove `storeProductData` implementation and forward to Core AI Service
- **Description**: Replace placeholder function with actual API call to Core AI Service
- **Priority**: High
- **Owner**: Shopify App Team
- **Timeline**: Week 3-4
- **Acceptance Criteria**: Product data is sent to Core AI Service instead of local storage

### 4.4 Configuration Management

#### 4.4.1 Implement Configuration Sync (MEDIUM)
- **Task**: Update UI controls to sync with Core AI Service configuration
- **Description**: Enable frequency caps, brand tone, and AI status changes to propagate to Core AI Service
- **Priority**: Medium
- **Owner**: Frontend Team
- **Timeline**: Week 4-5
- **Acceptance Criteria**: Configuration changes in Shopify App are sent to and applied by Core AI Service

#### 4.4.2 Update Configuration UI (MEDIUM)
- **Task**: Ensure UI reflects actual Core AI Service configuration
- **Description**: Update dashboard controls to show and modify actual Core AI Service settings
- **Priority**: Medium
- **Owner**: Frontend Team
- **Timeline**: Week 4-5
- **Acceptance Criteria**: UI controls affect actual Core AI Service behavior and show current settings

### 4.5 Error Handling & Fallback

#### 4.5.1 Implement Graceful Degradation (MEDIUM)
- **Task**: Add fallback procedures when Core AI Service is unavailable
- **Description**: Create appropriate user feedback when Core AI Service is unreachable
- **Priority**: Medium
- **Owner**: Frontend Team
- **Timeline**: Week 5-6
- **Acceptance Criteria**: Clear error messaging when Core AI Service is unavailable

#### 4.5.2 Add Service Health Monitoring (LOW-MEDIUM)
- **Task**: Use `AICoreService.getHealthStatus()` to monitor service availability
- **Description**: Add health checks and display service status to users
- **Priority**: Low-Medium
- **Owner**: Frontend Team
- **Timeline**: Week 6
- **Acceptance Criteria**: Service health monitoring with appropriate user notifications

### 4.6 Uninstall & Cleanup

#### 4.6.1 Enhance Uninstall Webhook Handling (MEDIUM) [COMPLETED]
- **Task**: Improve uninstall webhook processing to notify Core AI Service
- **Description**: Ensure uninstall events properly trigger cleanup in Core AI Service
- **Priority**: Medium
- **Owner**: Shopify App Team
- **Timeline**: Week 6
- **Acceptance Criteria**: Uninstall events properly communicated to Core AI Service
- **Status**: Uninstall webhook enhanced to notify Core AI Service about store uninstallations

## 5. Cross-Service Integration Points

### 5.1 Webhook Reliability Improvements

#### 5.1.1 Implement Event Forwarding Retry Mechanism (COMPLETED)
- **Task**: Add retry logic for webhook forwarding between services
- **Description**: Ensure events forwarded from Shopify App to Core AI Service have reliable delivery with exponential backoff
- **Priority**: Critical
- **Owner**: Shopify App Team
- **Timeline**: Week 1
- **Acceptance Criteria**: Webhook events are retried up to 3 times with exponential backoff before failing
- **Status**: Implemented in webhook worker with circuit breaker and retry logic

#### 5.1.2 Implement Event Deduplication (COMPLETED)
- **Task**: Add signature-based deduplication for incoming webhooks
- **Description**: Prevent duplicate processing of Shopify webhooks using Redis cache
- **Priority**: High
- **Owner**: Shopify App Team
- **Timeline**: Week 1
- **Acceptance Criteria**: Duplicate webhook events are detected and skipped
- **Status**: Implemented with in-memory cache, can be upgraded to Redis later

#### 5.1.3 Implement Lightweight Queuing with Redis (COMPLETED)
- **Task**: Add Redis-based queuing for webhook processing
- **Description**: Queue webhook events for background processing to prevent timeouts
- **Priority**: High
- **Owner**: Both Teams
- **Timeline**: Week 2
- **Acceptance Criteria**: Webhook events are queued in Redis and processed asynchronously
- **Status**: Implemented with in-memory queue, can be upgraded to Redis later

#### 5.1.4 Implement Circuit Breaker Pattern (COMPLETED)
- **Task**: Add circuit breaker for Core AI Service calls
- **Description**: Prevent cascading failures when Core AI Service is unavailable
- **Priority**: Medium
- **Owner**: Shopify App Team
- **Timeline**: Week 2
- **Acceptance Criteria**: Service calls fail fast during outages and recover automatically
- **Status**: Implemented in webhook worker

#### 5.1.5 Add Rate Limiting Per Store (COMPLETED)
- **Task**: Implement per-store rate limiting for webhooks
- **Description**: Prevent webhook spam from overwhelming the system
- **Priority**: Medium
- **Owner**: Shopify App Team
- **Timeline**: Week 2
- **Acceptance Criteria**: Each store limited to 100 events per minute
- **Status**: Implemented in shopify.ts webhook processor

#### 5.1.6 Add Basic Monitoring & Metrics (COMPLETED)
- **Task**: Implement webhook processing monitoring
- **Description**: Track success/failure rates and processing times
- **Priority**: Medium
- **Owner**: Both Teams
- **Timeline**: Week 3
- **Acceptance Criteria**: Webhook processing metrics are logged and monitored
- **Status**: Implemented with monitoring script

#### 5.1.7 Implement Process Manager for Workers (COMPLETED)
- **Task**: Set up PM2 or similar process manager for webhook workers
- **Description**: Ensure webhook processing workers automatically restart if they crash
- **Priority**: Medium
- **Owner**: DevOps Team
- **Timeline**: Week 3
- **Acceptance Criteria**: Webhook workers automatically restart on failure and maintain uptime
- **Status**: Implemented with PM2 configuration file

### 5.2 API Contract Definition (CRITICAL)
- **Task**: Document all API endpoints and data contracts between services
- **Description**: Create comprehensive API documentation with clear responsibility definitions
- **Priority**: Critical
- **Owner**: Both Teams
- **Timeline**: Week 7
- **Acceptance Criteria**: Complete API documentation with clear responsibility definitions

### 5.3 Integration Testing (MEDIUM)
- **Task**: Add comprehensive tests for cross-service operations
- **Description**: Expand integration tests to cover all cross-service interactions
- **Priority**: Medium
- **Owner**: QA Team
- **Timeline**: Week 7-8
- **Acceptance Criteria**: Comprehensive integration tests covering all cross-service operations

### 5.4 Monitoring & Observability (LOW-MEDIUM)
- **Task**: Implement cross-service logging and monitoring
- **Description**: Add correlation IDs and unified monitoring across both services
- **Priority**: Low-Medium
- **Owner**: DevOps Team
- **Timeline**: Week 8-9
- **Acceptance Criteria**: Unified logging and monitoring with correlation IDs across services

## 6. Timeline Summary

### Phase 1: Critical Foundation (Weeks 1-3)
- Event processing and storage consolidation
- Revenue attribution implementation
- Dashboard connection to real metrics

### Phase 2: Data Management (Weeks 3-5)
- Customer and product data ownership clarification
- Configuration synchronization
- Messaging execution centralization

### Phase 3: Resilience & Monitoring (Weeks 5-9)
- Error handling improvements
- API documentation and contracts
- Integration testing and monitoring

## 7. Success Metrics

- Zero data duplication between services
- Real-time metrics displayed in Shopify app dashboard
- Clear API boundaries with documented responsibilities
- Proper error handling with graceful degradation
- Successful configuration synchronization
- Coordinated uninstall processes

## 8. Risk Mitigation

- Regular cross-team communication meetings
- Staged rollouts with rollback capabilities
- Comprehensive testing before production deployment
- Clear documentation of API contracts and responsibilities

## 9. Additional Feature Requirements

### 9.1 Billing & Subscription Management

#### 9.1.1 Implement Subscription Plans (CRITICAL)
- **Task**: Add subscription tier management and billing integration
- **Description**: Integrate with payment provider (Stripe) for recurring billing, usage tracking, and subscription management
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 7-8
- **Acceptance Criteria**: Customers can subscribe, upgrade/downgrade, and manage billing information
- **Status**: [PLANNED]

#### 9.1.2 Subscription-Based Feature Access (CRITICAL)
- **Task**: Implement feature access control based on subscription tier
- **Description**: Restrict or enable features based on customer subscription level
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 8-9
- **Acceptance Criteria**: Different subscription tiers have appropriate feature access
- **Status**: [PLANNED]

### 9.2 Advanced Configuration & Personalization

#### 9.2.1 Granular Campaign Configuration (HIGH)
- **Task**: Add detailed configuration options for campaigns
- **Description**: Enable merchants to configure campaign timing, personalization, and targeting parameters
- **Priority**: High
- **Owner**: Backend Team
- **Timeline**: Week 9-10
- **Acceptance Criteria**: Merchants can customize campaign behavior extensively
- **Status**: [PLANNED]

### 9.3 Advanced Analytics & Reporting

#### 9.3.1 Business Intelligence Dashboard (HIGH)
- **Task**: Extend dashboard with advanced analytics
- **Description**: Add cohort analysis, funnel tracking, and ROI attribution visualization
- **Priority**: High
- **Owner**: Frontend Team
- **Timeline**: Week 10-11
- **Acceptance Criteria**: Advanced business metrics and reporting available
- **Status**: [PLANNED]

### 9.4 Customer Support & Self-Service

#### 9.4.1 Help Center Integration (MEDIUM)
- **Task**: Add help documentation and support features
- **Description**: Implement help articles, FAQ, and support ticket system
- **Priority**: Medium
- **Owner**: Frontend Team
- **Timeline**: Week 11-12
- **Acceptance Criteria**: Customers can access help resources and contact support
- **Status**: [PLANNED]

### 9.5 Advanced AI Features

#### 9.5.1 Predictive Analytics (HIGH)
- **Task**: Add predictive modeling capabilities
- **Description**: Implement customer lifetime value modeling and advanced segmentation
- **Priority**: High
- **Owner**: AI/ML Team
- **Timeline**: Week 12-14
- **Acceptance Criteria**: AI models predict customer behavior and value
- **Status**: [PLANNED]

### 9.6 Integration Ecosystem

#### 9.6.1 Multi-Platform Support (HIGH)
- **Task**: Support additional e-commerce platforms
- **Description**: Extend to WooCommerce, BigCommerce, and Magento platforms
- **Priority**: High
- **Owner**: Backend Team
- **Timeline**: Week 14-16
- **Acceptance Criteria**: Application works with multiple e-commerce platforms
- **Status**: [PLANNED]

### 9.7 A/B Testing Framework

#### 9.7.1 Experimentation Engine (MEDIUM)
- **Task**: Implement A/B testing capabilities
- **Description**: Allow testing of different campaign strategies and messaging
- **Priority**: Medium
- **Owner**: Backend Team
- **Timeline**: Week 16-17
- **Acceptance Criteria**: Merchants can run experiments to optimize performance
- **Status**: [PLANNED]

### 9.8 Data Privacy & Compliance

#### 9.8.1 Enhanced GDPR Compliance (CRITICAL)
- **Task**: Implement comprehensive privacy controls
- **Description**: Add consent management, data portability, and privacy controls
- **Priority**: Critical
- **Owner**: Backend Team
- **Timeline**: Week 7-8
- **Acceptance Criteria**: Full compliance with privacy regulations
- **Status**: [PLANNED]