# Edge Case Handler Implementation Guide

## Overview

This document describes the comprehensive edge case handling system implemented for the AI decision engine. The system protects against duplicate events, processing failures, late purchases, and other production scenarios that could compromise system reliability.

## Key Edge Cases Handled

### 1. Duplicate Events (Double Events)
**Problem**: Events triggered multiple times for same action
**Solution**: 30-minute cooldown period with signature-based deduplication

### 2. Processing Retries
**Problem**: Network failures or temporary issues causing missed events
**Solution**: Exponential backoff retry logic with idempotent processing

### 3. Late Purchases
**Problem**: Customers purchase after abandonment campaigns are triggered
**Solution**: Real-time purchase detection with automatic campaign cancellation

## Implementation Components

### EventDeduplicator
```python
class EventDeduplicator:
    async def is_duplicate_event(self, event_data: Dict, customer_id: str) -> bool:
        # Generates event signature and checks cooldown period
        # Uses both in-memory cache and database for robustness
```

**Features**:
- Signature-based event identification
- Configurable cooldown periods (default: 30 minutes)
- In-memory cache for performance
- Database persistence for durability

### RetryHandler
```python
class RetryHandler:
    async def process_with_retry(self, event_data: Dict, store_id: str, processor_func):
        # Implements exponential backoff retry logic
        # Ensures idempotent processing
```

**Features**:
- Exponential backoff (1s, 2s, 4s, ... up to 5 minutes)
- Maximum retry limit (default: 3 attempts)
- Idempotent processing using external event IDs
- Detailed logging of retry attempts

### LatePurchaseHandler
```python
class LatePurchaseHandler:
    async def handle_late_purchase(self, original_event: Dict, customer_id: str, store_id: str):
        # Detects purchases made after events and cancels irrelevant campaigns
```

**Features**:
- Real-time purchase detection
- Session-based purchase identification (30-minute window)
- Automatic campaign cancellation
- Detailed timing analysis

### EdgeCaseOrchestrator
```python
class EdgeCaseOrchestrator:
    async def process_event_safely(self, event_data: Dict, store_id: str, decision_processor):
        # Coordinates all edge case protections
```

## Integration with Decision Engine

### State Machine Integration
The edge case handlers integrate seamlessly with the existing state machine:

```python
class EdgeCaseAwareStateMachine:
    async def process_event_with_edge_cases(self, event_data: Dict, store_id: str):
        # Applies all edge case protections before state transitions
        # Maintains existing business logic while adding reliability
```

### Pre-send Safety Gate Integration
Edge case handling works in conjunction with the pre-send safety gate:

```
Event → Edge Case Protection → State Machine → Pre-send Safety Gate → Execution
```

## Configuration Options

### EdgeCaseConfig
```python
class EdgeCaseConfig:
    event_cooldown_minutes = 30        # Duplicate detection window
    max_retries = 3                    # Maximum retry attempts
    retry_base_delay_seconds = 1       # Initial retry delay
    retry_max_delay_seconds = 300      # Maximum retry delay (5 minutes)
    late_purchase_window_hours = 2     # Window for late purchase detection
```

## Test Coverage

### Automated Tests
The system includes comprehensive test coverage:

- **TestEventDeduplicator**: Validates duplicate detection logic
- **TestRetryHandler**: Tests retry mechanisms and backoff
- **TestLatePurchaseHandler**: Verifies late purchase detection
- **TestEdgeCaseOrchestrator**: Integration testing of all components
- **TestIntegrationScenarios**: Real-world scenario testing

### Demo Results
The edge case handler demo shows:
- ✅ Duplicate events properly blocked (30-minute cooldown)
- ✅ Retry logic working with exponential backoff
- ✅ Idempotent processing preventing double execution
- ✅ Late purchase detection cancelling irrelevant campaigns
- ✅ Same-session purchases automatically handled

## Production Considerations

### Performance Impact
- **Minimal overhead**: In-memory caching for fast duplicate detection
- **Asynchronous processing**: Non-blocking retry mechanisms
- **Efficient database queries**: Optimized lookups for event history

### Monitoring and Logging
- **Detailed logging**: All edge case detections logged
- **Metrics collection**: Retry counts, duplicate rates, late purchase frequency
- **Error tracking**: Failed processing attempts with context

### Scalability
- **Cache management**: Automatic cleanup of old signatures
- **Database optimization**: Indexed queries for event lookups
- **Concurrent safety**: Thread-safe operations for high-volume scenarios

## Deployment Integration

### Webhook Endpoint Integration
```python
# Enhanced webhook endpoint with edge case protection
async def receive_shopify_webhook(request: Request):
    event_data = await request.json()
    shop_domain = request.headers.get('x-shopify-shop-domain')
    
    # Apply edge case protections before processing
    result = await edge_case_aware_state_machine.process_event_with_edge_cases(
        event_data, store_id
    )
    
    return result
```

### Database Schema Requirements
The system requires these database tables:
- `events` - Event storage with external IDs for idempotency
- `event_timestamps` - For duplicate detection tracking
- `customer_orders` - For late purchase detection
- `campaigns` - For campaign cancellation tracking

## Best Practices

### 1. Configuration Tuning
- Adjust cooldown periods based on business requirements
- Tune retry parameters for your infrastructure reliability
- Set appropriate windows for late purchase detection

### 2. Monitoring Setup
- Track duplicate event rates to identify system issues
- Monitor retry frequencies to detect upstream problems
- Measure late purchase detection effectiveness

### 3. Incident Response
- Log all edge case interventions for debugging
- Set up alerts for high duplicate or retry rates
- Maintain runbooks for common edge case scenarios

## Future Enhancements

### Planned Improvements
1. **Machine Learning Integration**: Predictive duplicate detection
2. **Advanced Retry Strategies**: Circuit breaker patterns
3. **Enhanced Purchase Detection**: Cross-session purchase linking
4. **Real-time Analytics**: Dashboard for edge case metrics

### Scalability Features
1. **Distributed Caching**: Redis-based signature storage
2. **Rate Limiting**: Per-customer event rate controls
3. **Batch Processing**: Bulk edge case evaluation
4. **Streaming Analytics**: Real-time edge case detection

This edge case handling system provides enterprise-grade reliability while maintaining the flexibility and performance required for real-time AI decision making.