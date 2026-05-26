# Fix: "Object of type Decimal is not JSON serializable" Error

## Root Cause Analysis

The error occurs in [database_service.py:931](file:///E:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/database_service.py#L931) when `json.dumps()` is called to serialize `context_payload` at line 944.

The `custom_json_encoder` function (lines 925-931) only handles `UUID` and `datetime` types — it does **not** handle `Decimal`:

```python
def custom_json_encoder(obj):
    from datetime import datetime, timezone
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")
```

### Where the Decimal values come from

The primary source is **`event_record.payload`** — a PostgreSQL JSONB column. When `psycopg2` reads JSONB data, it deserializes numeric values as Python `Decimal` objects (not `float`). This is a well-known psycopg2 behavior.

The data flow:
1. `event_processor.py:900` reads `event_record.payload` from the `events` table
2. This payload (containing Shopify webhook data with price fields like `total_price`, `subtotal_price`, etc.) is embedded directly into `trigger_event_data["payload"]`
3. `event_processor.py:924-931` builds the `context` dict including `trigger_event_data`
4. `campaign_scheduler.py:518` passes it as `context_payload=context` to `AIContextCreateInternal`
5. `database_service.py:944` calls `json.dumps(context_data.context_payload, default=custom_json_encoder)` — **BOOM**: Decimal values in the Shopify payload cause the TypeError

### Existing patterns in the codebase

The project uses two patterns for handling Decimal before JSON serialization:
- **`float()` conversion** — the dominant pattern (~100+ calls across 10+ files), e.g., `metrics_aggregation_service.py`, `refund_service.py`, `attribution_service.py`
- **`default=str`** in `json.dumps()` — used in 10 locations (e.g., `audit_service.py`), converts Decimal to string representation

## Implementation Plan

### Step 1: Add `Decimal` handling to `custom_json_encoder` in `database_service.py`

Add a `Decimal` branch to the existing `custom_json_encoder` function that converts `Decimal` to `float`. This is consistent with the dominant pattern in the codebase.

**File**: `backend/app/services/database_service.py`, lines 925-931

**Change**:
```python
def custom_json_encoder(obj):
    from datetime import datetime, timezone
    from decimal import Decimal
    if isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")
```

This is a minimal, targeted fix that:
- Follows the existing codebase convention (converting Decimal → float)
- Handles all current and future Decimal values in `context_payload` regardless of source
- Does not require changes to any caller code
- Preserves numeric precision for typical monetary values (2 decimal places)

### Step 2: Verify no other `custom_json_encoder` instances need the same fix

Search result confirms there is **only one** `custom_json_encoder` in the entire codebase, so this single change is sufficient.
