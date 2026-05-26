# Table Investigation Report: unsubscribe_logs, email_delivery_logs, checkouts

**Date:** 2026-04-08  
**Investigator:** AI Assistant  
**Status:** ✅ COMPLETE

---

## Executive Summary

| Table | Status | Row Count | Actively Used | Can Delete? | Risk Level |
|-------|--------|-----------|---------------|-------------|------------|
| `unsubscribe_logs` | ✅ Active | 0 | YES | ❌ NO | 🔴 HIGH (Legal/Compliance) |
| `email_delivery_logs` | ⚠️ Orphaned | 0 | NO | ⚠️ Review | 🟡 LOW |
| `checkouts` | ⚠️ Orphaned | 0 | NO | ⚠️ Review | 🟡 LOW |

---

## 1. unsubscribe_logs Table

### 1.1 Overview
**Purpose:** Compliance audit trail for unsubscribe events (CAN-SPAM, GDPR compliance)

### 1.2 Database Schema
```sql
- id: uuid NOT NULL (PK)
- customer_id: uuid NOT NULL (FK -> customers.id)
- store_id: uuid NOT NULL (FK -> stores.id)
- action: character varying NOT NULL
- source: character varying NOT NULL
- ip_address: character varying NULL
- user_agent: text NULL
- previous_preferences: text NULL
- new_preferences: text NULL
- reason: text NULL
- created_at: timestamp without time zone NULL
```

### 1.3 Code References

**ORM Model:** ✅ YES
- File: `app/models/email_preference.py` (lines 44-66)
- Class: `UnsubscribeLog(Base)` - Full SQLAlchemy ORM model

**Service Layer:** ✅ YES
- File: `app/services/unsubscribe_service.py`
- Writes: `_log_unsubscribe_event()` method (line 305-318)
- Reads: `get_unsubscribe_logs()` method (line 320-340)

**API Endpoints:** ✅ YES
- File: `app/api/v1/endpoints/unsubscribe.py`
- All unsubscribe/resubscribe/preference-update endpoints use the service

**Tests:** ✅ YES
- File: `tests/test_unsubscribe_db.py`
- Tests verify log entries are created (lines 175, 321)

**Migrations:** ✅ YES
- Created in: `alembic/versions/007_add_refund_unsubscribe_models.py` (lines 103-117)
- Indexes: `ix_unsubscribe_logs_customer_id`, `ix_unsubscribe_logs_created_at`

### 1.4 Foreign Key Dependencies
- `unsubscribe_logs.customer_id` → `customers.id`
- `unsubscribe_logs.store_id` → `stores.id`

### 1.5 Why It's Empty
- The application is new/unsubscribe feature recently added
- No customers have unsubscribed yet
- This is expected for a new installation

### 1.6 Risk Assessment: 🔴 HIGH
**DO NOT DELETE** - This table is:
1. **Legally required** for CAN-SPAM Act compliance (US)
2. **Legally required** for GDPR compliance (EU) - proof of consent withdrawal
3. **Actively used** by the unsubscribe service
4. **Has API endpoints** that depend on it

**Impact of deletion:**
- Loss of compliance audit trail
- Potential legal liability
- Unsubscribe functionality would break

### 1.7 Recommendation
**KEEP** - This table is essential for legal compliance and is actively used by the application.

---

## 2. email_delivery_logs Table

### 2.1 Overview
**Purpose:** Track email delivery status (delivered, opened, clicked, unsubscribed) for analytics

### 2.2 Database Schema
```sql
- id: uuid NOT NULL (PK)
- message_id: uuid NULL (FK -> messages.id)
- delivered: boolean NULL
- opened: boolean NULL
- clicked: boolean NULL
- unsubscribed: boolean NULL
```

### 2.3 Code References

**ORM Model:** ❌ NO
- Only Pydantic models exist: `app/models/email_delivery.py`
- Classes: `EmailDeliveryLogBase`, `EmailDeliveryLogCreate`, `EmailDeliveryLogUpdate`, `EmailDeliveryLogInDBBase`, `EmailDeliveryLog`
- **NO SQLAlchemy ORM model** - Not a database-mapped class

**Service Layer:** ❌ NO
- No services write to this table
- No services read from this table

**API Endpoints:** ❌ NO
- No API endpoints reference this table

**Tests:** ⚠️ MINIMAL
- File: `test_ai_messaging_sync.py` (line 172-184)
- Only tests Pydantic model instantiation, not database operations

**Migrations:** ❌ NO
- Table exists in schema files but no Alembic migration creates it
- Found in: `local_database_schema_actual.sql`, `supabase_ready_schema.sql`

**Cleanup Code:** ✅ YES
- File: `app/services/database_service.py` (lines 3904-3913)
- Only used for DELETE during store cleanup

### 2.4 Foreign Key Dependencies
- `email_delivery_logs.message_id` → `messages.id`

### 2.5 Why It's Empty
- **Feature was never fully implemented**
- The table was created in raw SQL schema but no code writes to it
- Email delivery tracking may be handled differently (e.g., via webhooks to `messages` table)

### 2.6 Risk Assessment: 🟡 LOW
**Can be deleted** with minimal risk:
1. No code writes to this table
2. No code reads from this table
3. No ORM model exists
4. Only referenced in cleanup code (which handles missing tables gracefully)

**Impact of deletion:**
- Minimal functional impact
- May affect store cleanup if not handled gracefully

### 2.7 Recommendation
**SAFE TO DELETE** - But verify:
1. Check if any external analytics tools depend on this table
2. Check if any reports query this table
3. Consider implementing the feature instead of deleting

---

## 3. checkouts Table

### 3.1 Overview
**Purpose:** Track abandoned checkouts for cart/checkout abandonment campaigns

### 3.2 Database Schema
```sql
- id: uuid NOT NULL (PK)
- store_id: uuid NULL (FK -> stores.id)
- customer_id: uuid NULL (FK -> customers.id)
- cart_value: numeric NULL
- created_at: timestamp with time zone NULL
- completed: boolean NULL
```

### 3.3 Code References

**ORM Model:** ❌ NO
- Only Pydantic models exist: `app/models/checkout.py`
- Classes: `CheckoutCreateRequest`, `CheckoutCreateInternal`, `CheckoutCreate`, `CheckoutUpdate`, `CheckoutInDBBase`, `Checkout`
- **NO SQLAlchemy ORM model** - Not a database-mapped class

**Service Layer:** ❌ NO
- No services write to this table
- No services read from this table

**API Endpoints:** ❌ NO
- No API endpoints reference this table directly

**Event Processing:** ⚠️ INDIRECT
- File: `app/services/event_processor.py` (lines 337-339)
- Handles Shopify webhook events: `checkouts/create`, `checkouts/update`, `checkouts/updated`
- But stores events in generic `events` table, NOT in `checkouts` table

**Tests:** ❌ NO
- No tests create data in this table

**Migrations:** ❌ NO
- Table exists in schema files but no Alembic migration creates it
- Found in: `local_database_schema_actual.sql`, `supabase_ready_schema.sql`

### 3.4 Foreign Key Dependencies
- `checkouts.store_id` → `stores.id`
- `checkouts.customer_id` → `customers.id`

### 3.5 Why It's Empty
- **Feature was never fully implemented**
- The application uses the generic `events` table for checkout tracking
- Checkout abandonment campaigns work with `events` table, not this dedicated table

### 3.6 Risk Assessment: 🟡 LOW
**Can be deleted** with minimal risk:
1. No code writes to this table
2. No code reads from this table
3. No ORM model exists
4. Application uses `events` table instead

**Impact of deletion:**
- Minimal functional impact
- Checkout abandonment works via `events` table

### 3.7 Recommendation
**SAFE TO DELETE** - But verify:
1. Check if any external integrations depend on this table
2. Confirm checkout abandonment works via `events` table
3. Check if any reports query this table

---

## 4. Detailed Findings

### 4.1 ORM Model Status

| Table | SQLAlchemy ORM | Pydantic Only | Usage |
|-------|----------------|---------------|-------|
| `unsubscribe_logs` | ✅ YES | ❌ | Full database operations |
| `email_delivery_logs` | ❌ NO | ✅ YES | No database operations |
| `checkouts` | ❌ NO | ✅ YES | No database operations |

### 4.2 Write Operations

| Table | Service Writes | API Writes | Background Jobs |
|-------|----------------|------------|-----------------|
| `unsubscribe_logs` | ✅ YES | ✅ YES | ❌ |
| `email_delivery_logs` | ❌ NO | ❌ NO | ❌ |
| `checkouts` | ❌ NO | ❌ NO | ❌ |

### 4.3 Read Operations

| Table | Service Reads | API Reads | Reports/Analytics |
|-------|---------------|-----------|-------------------|
| `unsubscribe_logs` | ✅ YES | ✅ YES | ✅ YES |
| `email_delivery_logs` | ❌ NO | ❌ NO | ❌ NO |
| `checkouts` | ❌ NO | ❌ NO | ❌ NO |

### 4.4 Foreign Key Relationships

```
unsubscribe_logs
├── customer_id → customers.id
└── store_id → stores.id

email_delivery_logs
└── message_id → messages.id

checkouts
├── store_id → stores.id
└── customer_id → customers.id
```

---

## 5. Recommendations

### 5.1 unsubscribe_logs
**ACTION: KEEP**

This table is essential for:
- CAN-SPAM Act compliance (US law)
- GDPR compliance (EU regulation)
- Active unsubscribe functionality

**No action required.**

### 5.2 email_delivery_logs
**ACTION: DECISION REQUIRED**

Options:
1. **Implement the feature** - Add code to track email delivery, opens, clicks
2. **Delete the table** - If not needed, remove to reduce schema complexity

**Before deleting, verify:**
- [ ] No external analytics tools use this table
- [ ] No reports query this table
- [ ] No third-party integrations depend on it

### 5.3 checkouts
**ACTION: DECISION REQUIRED**

Options:
1. **Implement the feature** - Use dedicated table for checkout tracking
2. **Delete the table** - Continue using `events` table (current approach)

**Before deleting, verify:**
- [ ] Checkout abandonment works via `events` table
- [ ] No external integrations use this table
- [ ] No reports query this table

---

## 6. Migration Scripts (If Deletion is Desired)

### 6.1 Delete email_delivery_logs

```python
"""Delete email_delivery_logs table

Revision ID: xxx
Revises: yyy
Create Date: 2026-04-08

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'xxx'
down_revision: Union[str, None] = 'yyy'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop foreign key constraint first
    op.drop_constraint('email_delivery_logs_message_id_fkey', 'email_delivery_logs', type_='foreignkey')
    
    # Drop the table
    op.drop_table('email_delivery_logs')


def downgrade() -> None:
    # Recreate table
    op.create_table(
        'email_delivery_logs',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('message_id', sa.UUID(), nullable=True),
        sa.Column('delivered', sa.Boolean(), nullable=True),
        sa.Column('opened', sa.Boolean(), nullable=True),
        sa.Column('clicked', sa.Boolean(), nullable=True),
        sa.Column('unsubscribed', sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Recreate foreign key
    op.create_foreign_key(
        'email_delivery_logs_message_id_fkey',
        'email_delivery_logs',
        'messages',
        ['message_id'],
        ['id']
    )
```

### 6.2 Delete checkouts

```python
"""Delete checkouts table

Revision ID: xxx
Revises: yyy
Create Date: 2026-04-08

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'xxx'
down_revision: Union[str, None] = 'yyy'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop foreign key constraints first
    op.drop_constraint('checkouts_store_id_fkey', 'checkouts', type_='foreignkey')
    op.drop_constraint('checkouts_customer_id_fkey', 'checkouts', type_='foreignkey')
    
    # Drop the table
    op.drop_table('checkouts')


def downgrade() -> None:
    # Recreate table
    op.create_table(
        'checkouts',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('store_id', sa.UUID(), nullable=True),
        sa.Column('customer_id', sa.UUID(), nullable=True),
        sa.Column('cart_value', sa.Numeric(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed', sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Recreate foreign keys
    op.create_foreign_key(
        'checkouts_store_id_fkey',
        'checkouts',
        'stores',
        ['store_id'],
        ['id']
    )
    op.create_foreign_key(
        'checkouts_customer_id_fkey',
        'checkouts',
        'customers',
        ['customer_id'],
        ['id']
    )
```

---

## 7. Next Steps

1. **For unsubscribe_logs:** No action needed - table is actively used and legally required

2. **For email_delivery_logs:**
   - Decide: Implement feature OR delete table
   - If deleting: Run verification checks first
   - If implementing: Create service layer and API endpoints

3. **For checkouts:**
   - Decide: Implement feature OR delete table
   - If deleting: Verify checkout abandonment works via `events` table
   - If implementing: Migrate code from `events` table to `checkouts` table

4. **General:**
   - Document decision in project wiki
   - Update architecture diagrams
   - Communicate changes to team

---

## Appendix A: Code Search Results

### A.1 unsubscribe_logs References
```
app/models/email_preference.py:46 (ORM model)
app/services/unsubscribe_service.py:305-340 (write/read)
app/api/v1/endpoints/unsubscribe.py (API endpoints)
tests/test_unsubscribe_db.py (tests)
alembic/versions/007_add_refund_unsubscribe_models.py (migration)
```

### A.2 email_delivery_logs References
```
app/models/email_delivery.py (Pydantic only)
app/services/database_service.py:3904-3913 (cleanup only)
tests/test_ai_messaging_sync.py:172-184 (model test only)
```

### A.3 checkouts References
```
app/models/checkout.py (Pydantic only)
app/services/event_processor.py:337-339 (event handling, NOT table usage)
```

---

**END OF REPORT**
