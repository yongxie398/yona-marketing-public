# Comprehensive Database Service Documentation

## Overview
The Comprehensive Database Service provides complete CRUD operations for all PRD-compliant models, organized by functional modules. This service ensures full coverage of the database schema and maintains backward compatibility with existing code.

## Service Structure

### Core Components
- **`comprehensive_database_service.py`** - Complete implementation with all model operations
- **`database_service.py`** - Backward-compatible wrapper inheriting from comprehensive service

## Module Coverage

### 1. Multi-Tenancy Operations
Handles tenant and store management for the PRD schema.

**Methods:**
- `create_tenant(tenant_data: TenantCreate) -> Tenant`
- `get_tenant(tenant_id: UUID) -> Optional[Tenant]`
- `list_tenants(skip: int = 0, limit: int = 100) -> List[Tenant]`
- `create_store(store_data: StoreCreate) -> Store`
- `get_store(store_id: UUID) -> Optional[Store]`

### 2. Customer Operations
Manages customer data and lifecycle operations.

**Methods:**
- `create_customer(customer_data: CustomerCreate) -> Customer`
- `get_customer(customer_id: UUID) -> Optional[Customer]`
- `update_customer(customer_id: UUID, customer_data: CustomerUpdate) -> Optional[Customer]`

### 3. Catalog Operations
Handles product catalog and order management.

**Methods:**
- `create_product(product_data: ProductCreate) -> Product`
- `get_product(product_id: UUID) -> Optional[Product]`
- `create_order(order_data: OrderCreate) -> Order`

### 4. Event Operations
Processes behavioral events and tracking.

**Methods:**
- `create_event(event_data: EventCreate) -> Event`

### 5. AI Engine Operations
Manages AI decision-making components and fatigue state.

**Methods:**
- `create_ai_context(context_data: AIContextCreate) -> AIContext`
- `create_ai_decision(decision_data: AIDecisionCreate) -> AIDecision`
- `update_fatigue_state(fatigue_data: FatigueStateCreate) -> FatigueState`
- `get_fatigue_state(store_id: UUID, customer_id: UUID) -> Optional[FatigueState]`

### 6. Communication Operations
Handles messaging and content templates.

**Methods:**
- `create_message(message_data: MessageCreate) -> Message`
- `create_content_template(template_data: ContentTemplateCreate) -> ContentTemplate`

### 7. Analytics Operations
Manages revenue attribution and analytics data.

**Methods:**
- `create_revenue_attribution(attribution_data: RevenueAttributionCreate) -> RevenueAttribution`

### 8. System Operations
Provides system-level database utilities.

**Methods:**
- `health_check() -> Dict[str, Any]`
- `get_table_counts() -> Dict[str, int]`
- `get_database_stats() -> Dict[str, Any]`

## Usage Examples

### Creating a Tenant
```python
from app.services.database_service import DatabaseService
from app.models import TenantCreate

tenant_data = TenantCreate(
    name="Acme Corporation",
    plan="premium",
    status="active"
)

tenant = await DatabaseService.create_tenant(tenant_data)
print(f"Created tenant: {tenant.id}")
```

### Managing Customers
```python
from app.models import CustomerCreate, CustomerUpdate

# Create customer
customer_data = CustomerCreate(
    store_id=store_id,
    external_customer_id="shopify_12345",
    email="customer@example.com",
    first_name="John",
    last_name="Doe",
    marketing_opt_in=True
)

customer = await DatabaseService.create_customer(customer_data)

# Update customer
update_data = CustomerUpdate(
    email="newemail@example.com",
    marketing_opt_in=False
)

updated_customer = await DatabaseService.update_customer(customer.id, update_data)
```

### AI Decision Making
```python
from app.models import AIContextCreate, AIDecisionCreate

# Create AI context
context_data = AIContextCreate(
    store_id=store_id,
    customer_id=customer_id,
    trigger_event_id=event_id,
    context_payload={"purchase_history": [], "behavior_score": 0.8}
)

context = await DatabaseService.create_ai_context(context_data)

# Create AI decision
decision_data = AIDecisionCreate(
    context_id=context.id,
    decision_type="send_campaign",
    campaign_type="abandoned_cart",
    channel="email",
    scheduled_at=datetime.utcnow(),
    decision_reason="High engagement score detected"
)

decision = await DatabaseService.create_ai_decision(decision_data)
```

### Managing Fatigue State
```python
from app.models import FatigueStateCreate

# Update fatigue state
fatigue_data = FatigueStateCreate(
    store_id=store_id,
    customer_id=customer_id,
    messages_24h=2,
    messages_7d=5,
    last_sent_at=datetime.utcnow()
)

fatigue_state = await DatabaseService.update_fatigue_state(fatigue_data)

# Retrieve fatigue state
current_state = await DatabaseService.get_fatigue_state(store_id, customer_id)
```

## Transaction Safety
All operations use SQLAlchemy sessions with automatic transaction management:
- Automatic commit on successful operations
- Automatic rollback on exceptions
- Proper session cleanup

## Error Handling
- Comprehensive exception handling for database operations
- Meaningful error messages for debugging
- Graceful degradation for non-critical operations

## Performance Considerations
- Efficient SQL queries with proper indexing considerations
- Pagination support for list operations
- Batch operations where applicable
- Connection pooling through SQLAlchemy engine

## Migration Path
1. **Current**: Using existing `DatabaseService` (maintains backward compatibility)
2. **Transition**: Gradually adopt methods from `ComprehensiveDatabaseService`
3. **Future**: Direct usage of `ComprehensiveDatabaseService`

## Testing
The service includes comprehensive test coverage:
- Unit tests for individual operations
- Integration tests for cross-table operations
- Performance benchmarks for critical paths

## Best Practices
1. Always use the appropriate model types for type safety
2. Handle Optional returns appropriately in calling code
3. Use transactions for related operations
4. Monitor database performance metrics
5. Log important operations for audit trails

This comprehensive service provides a robust foundation for all database operations in the PRD-compliant system.