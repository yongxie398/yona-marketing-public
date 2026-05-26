# Authentication Migration Analysis & Gap Assessment Plan

## Document Information

* **Version:** 1.0

* **Date:** 2026-04-20

* **Status:** Ready for Review

* **Author:** AI Assistant

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Current Implementation](#current-implementation)
3. [Gap Analysis](#gap-analysis)
4. [Risk Assessment](#risk-assessment)
5. [Implementation Roadmap](#implementation-roadmap)
6. [Testing Strategy](#testing-strategy)
7. [Appendix](#appendix)

***

## Executive Summary

### Overview

This document provides a comprehensive analysis of the authentication migration from JWT-based auth to a hybrid approach using:

* **Shopify Session Auth** for merchant-facing endpoints

* **JWT with Admin Roles** for internal/admin endpoints

* **API Key Auth** for service-to-service communication

### Key Findings

| Finding                              | Priority | Impact                  |
| ------------------------------------ | -------- | ----------------------- |
| Shopify session tokens not validated | HIGH     | Security vulnerability  |
| Users table needs to be created      | HIGH     | Required for admin auth |
| CSRF protection gaps                 | MEDIUM   | Security issue          |
| Audit logging incomplete             | MEDIUM   | Compliance risk         |

### Recommendations Summary

1. **Immediate:** Create users table and implement Shopify token validation
2. **Short-term:** Fix CSRF exemptions and improve audit logging
3. **Long-term:** Update documentation and code cleanup

***

## Current Implementation

### Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     AUTHENTICATION ARCHITECTURE                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────┐ │
│  │  JWT Auth       │  │  Shopify Session │  │  API Key Auth   │ │
│  │  (Admin Only)   │  │  (Merchant)      │  │  (Service)      │ │
│  └────────┬────────┘  └────────┬─────────┘  └────────┬────────┘ │
│           │                    │                     │          │
│           ▼                    ▼                     ▼          │
│  ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────┐ │
│  │ /admin/*        │  │ /billing/subscribe│  │ /webhooks/*     │ │
│  │ /users/me       │  │ /billing/upgrade  │  │ /events/*       │ │
│  │                 │  │ /billing/refunds  │  │ /ai/*           │ │
│  └─────────────────┘  └──────────────────┘  └─────────────────┘ │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 1. JWT Authentication (Admin-Only)

**Location:** `app/api/deps.py`

**Functions:**

| Function                    | Purpose                              | Usage                |
| --------------------------- | ------------------------------------ | -------------------- |
| `get_current_user()`        | Verifies JWT token + database lookup | All JWT endpoints    |
| `require_admin_user()`      | Requires admin role                  | Admin-only endpoints |
| `get_current_active_user()` | Checks user is active                | Optional enforcement |

**Endpoints Using JWT:**

| Endpoint                                      | Method | Purpose          |
| --------------------------------------------- | ------ | ---------------- |
| `/billing/admin/refund-requests/{id}/approve` | POST   | Approve refunds  |
| `/billing/admin/refund-requests/{id}/reject`  | POST   | Reject refunds   |
| `/users/me`                                   | GET    | Get user profile |

**Headers Required:**

```
Authorization: Bearer <jwt_token>
```

***

### 2. Shopify Session Authentication (Merchant-Facing)

**Location:** `app/api/deps.py`

**Functions:**

| Function                         | Purpose                        | Usage                      |
| -------------------------------- | ------------------------------ | -------------------------- |
| `verify_shopify_session()`       | Validates shop domain          | All Shopify auth endpoints |
| `get_current_shopify_merchant()` | Wrapper for merchant endpoints | Convenience function       |

**Endpoints Using Shopify Auth:**

| Endpoint                         | Method | Purpose             |
| -------------------------------- | ------ | ------------------- |
| `/billing/subscribe`             | POST   | Create subscription |
| `/billing/stores/{id}/upgrade`   | POST   | Upgrade plan        |
| `/billing/stores/{id}/downgrade` | POST   | Downgrade plan      |
| `/billing/stores/{id}/refunds`   | POST   | Request refund      |

**Query Parameters Required:**

```
?shop=example.myshopify.com
```

**Current Limitation:** Session token is accepted but NOT validated (see Gap 1)

***

### 3. API Key Authentication (Service-to-Service)

**Location:** `app/api/deps.py`

**Functions:**

| Function                  | Purpose                   | Usage                   |
| ------------------------- | ------------------------- | ----------------------- |
| `require_api_key()`       | Validates X-API-Key       | Service endpoints       |
| `require_admin_api_key()` | Validates X-Admin-API-Key | Admin service endpoints |

**Headers Required:**

```
X-API-Key: <api_key>
X-Admin-API-Key: <admin_api_key>  # For admin endpoints
```

**Environment Variables:**

```bash
AI_SERVICE_API_KEY=<min_32_chars>
ADMIN_API_KEY=<min_32_chars>
```

***

## Gap Analysis

### Gap 1: Shopify Session Token Validation (HIGH PRIORITY)

**Severity:** 🔴 CRITICAL

#### Current Implementation

```python
async def verify_shopify_session(
    request: Request,
    shop: Optional[str] = None,
    session_token: Optional[str] = Header(None, alias="X-Shopify-Session-Token")
)
```

#### Problem Description

The `session_token` parameter is accepted but **never validated**:

* ❌ No JWT verification of Shopify's session token

* ❌ No signature verification

* ❌ No claims validation (iss, dest, aud, sub)

* ❌ Shop domain extracted from query params, not token

#### Security Impact

* **Vulnerability:** Any request with a valid shop domain could impersonate that shop

* **Risk Level:** HIGH - Malicious actors could perform actions on behalf of any merchant

* **Attack Vector:** Crafted requests with shop parameter

#### Recommended Solution

**Implementation Steps:**

1. **Fetch Shopify Public Key**

```python
import requests
import jwt
from jwt import PyJWKClient

SHOPIFY_SESSION_TOKEN_URL = "https://shopify.dev/docs/apps/auth/oauth/session-tokens"

def get_shopify_public_key():
    """Fetch Shopify's public key for session token verification"""
    jwks_url = "https://shopify.com/.well-known/jwks.json"
    jwks_client = PyJWKClient(jwks_url)
    return jwks_client
```

1. **Validate Session Token**

```python
async def verify_shopify_session_token(
    session_token: str,
    shop: str
) -> dict:
    """
    Verify Shopify session token JWT.
    
    Args:
        session_token: JWT token from X-Shopify-Session-Token header
        shop: Expected shop domain
    
    Returns:
        Decoded token payload
    
    Raises:
        HTTPException: If token is invalid
    """
    try:
        # Get signing key
        jwks_client = get_shopify_public_key()
        signing_key = jwks_client.get_signing_key_from_jwt(session_token)
        
        # Decode and verify
        payload = jwt.decode(
            session_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=SHOPIFY_APP_CLIENT_ID,
            options={"require": ["exp", "nbf", "iat", "iss", "dest", "sub"]}
        )
        
        # Validate claims
        if payload.get("dest") != f"https://{shop}":
            raise HTTPException(
                status_code=401,
                detail="Session token shop mismatch"
            )
        
        if not payload.get("iss", "").endswith(".myshopify.com"):
            raise HTTPException(
                status_code=401,
                detail="Invalid token issuer"
            )
        
        return payload
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session token expired")
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid session token: {str(e)}")
```

1. **Update verifyshopifysession()**

```python
async def verify_shopify_session(
    request: Request,
    shop: Optional[str] = None,
    session_token: Optional[str] = Header(None, alias="X-Shopify-Session-Token")
) -> dict:
    """
    Verify Shopify embedded app session with proper token validation.
    """
    # Get shop from token if provided, otherwise from query params
    if session_token:
        # Extract shop from token
        try:
            unverified = jwt.decode(session_token, options={"verify_signature": False})
            shop = unverified.get("dest", "").replace("https://", "")
        except jwt.InvalidTokenError:
            pass
    
    if not shop:
        shop = request.query_params.get("shop")
    
    if not shop:
        raise HTTPException(
            status_code=401,
            detail="Shop domain required"
        )
    
    # Validate session token if provided
    if session_token:
        token_payload = await verify_shopify_session_token(session_token, shop)
    
    # Verify shop exists in database
    # ... rest of existing logic
```

#### Files to Modify

* `app/api/deps.py` - Add token validation logic

* `app/core/config.py` - Add `SHOPIFY_APP_CLIENT_ID` setting

#### Testing Requirements

* [ ] Valid session token accepted

* [ ] Expired token rejected

* [ ] Invalid signature rejected

* [ ] Wrong shop in token rejected

* [ ] Missing token falls back to query param (with warning)

***

### Gap 2: CSRF Protection Analysis for Billing Endpoints (MEDIUM PRIORITY)

**Severity:** 🟡 MEDIUM

#### Current State

```python
csrf_exempt_paths = {
    "/api/v1/webhooks/",      # ✅ External services - correct exemption
    "/api/v1/tracking/",      # ✅ Tracking pixels - correct exemption
    "/api/v1/health",         # ✅ Health checks - correct exemption
    "/api/v1/shops/",         # ⚠️ Review: Now uses API key auth
    "/api/v1/events/",        # ⚠️ Review: Now uses API key auth
    "/api/v1/messages/",      # ⚠️ Review: Now uses API key auth
    "/api/v1/ai/",            # ⚠️ Review: Now uses API key auth
    "/api/v1/billing/",       # 🔴 REMOVE: Now uses Shopify session auth
    "/api/v1/attribution/",   # ⚠️ Review: Now uses API key auth
    "/api/v1/gdpr/",          # ⚠️ Review: Now uses API key auth
    "/api/v1/stores/",        # ⚠️ Review: Now uses API key auth
}
```

#### Detailed Analysis

| Endpoint                                           | Auth Method     | CSRF Needed? | Current Status | Action              |
| -------------------------------------------------- | --------------- | ------------ | -------------- | ------------------- |
| `POST /billing/subscribe`                          | Shopify Session | **YES**      | Exempt         | 🔴 Remove exemption |
| `POST /billing/stores/{id}/upgrade`                | Shopify Session | **YES**      | Exempt         | 🔴 Remove exemption |
| `POST /billing/stores/{id}/downgrade`              | Shopify Session | **YES**      | Exempt         | 🔴 Remove exemption |
| `POST /billing/stores/{id}/refunds`                | Shopify Session | **YES**      | Exempt         | 🔴 Remove exemption |
| `POST /billing/admin/refund-requests/{id}/approve` | JWT (Admin)     | **YES**      | Exempt         | 🔴 Remove exemption |
| `POST /billing/admin/refund-requests/{id}/reject`  | JWT (Admin)     | **YES**      | Exempt         | 🔴 Remove exemption |
| `GET /billing/plans`                               | None (Public)   | NO           | Exempt         | ✅ Keep exemption    |
| `GET /billing/stores/{id}/dashboard`               | Shopify Session | **YES**      | Exempt         | 🔴 Remove exemption |

#### Recommended Changes

**File:** `app/main.py`

```python
# BEFORE
csrf_exempt_paths = {
    "/api/v1/webhooks/",
    "/api/v1/tracking/",
    "/api/v1/health",
    "/api/v1/shops/",
    "/api/v1/events/",
    "/api/v1/messages/",
    "/api/v1/ai/",
    "/api/v1/billing/",  # 🔴 REMOVE THIS
    "/api/v1/attribution/",
    "/api/v1/gdpr/",
    "/api/v1/stores/",
}

# AFTER
csrf_exempt_paths = {
    "/api/v1/webhooks/",      # External webhooks
    "/api/v1/tracking/",      # Tracking pixels (no cookies)
    "/api/v1/health",         # Health checks
    "/api/v1/shops/",         # API key auth
    "/api/v1/events/",        # API key auth
    "/api/v1/messages/",      # API key auth
    "/api/v1/ai/",            # API key auth
    # "/api/v1/billing/",     # 🔴 REMOVED - Now uses session auth
    "/api/v1/billing/plans",  # ✅ ADDED - Public read-only endpoint
    "/api/v1/attribution/",   # API key auth
    "/api/v1/gdpr/",          # API key auth
    "/api/v1/stores/",        # API key auth
}
```

#### CSRF Token Flow for Shopify Embedded App

1. **Initial Load:**

   * Shopify Admin loads embedded app

   * Backend sets CSRF cookie

   * Frontend receives CSRF token in response header

2. **Subsequent Requests:**

   * Frontend includes CSRF token in `X-CSRF-Token` header

   * Backend validates cookie matches header

   * Request proceeds if valid

3. **Implementation Notes:**

   * CSRF cookie must be `SameSite=None; Secure` for embedded app

   * Token must be included in all state-changing requests

   * Frontend needs to extract token from cookie or header

#### Testing Requirements

* [ ] CSRF token generated on app load

* [ ] POST request without token rejected (403)

* [ ] POST request with valid token accepted

* [ ] Token rotation works correctly

* [ ] Embedded app context handles CSRF properly

***

### Gap 3: Audit Logging Loses User Context (MEDIUM PRIORITY)

**Severity:** 🟡 MEDIUM

#### Current Implementation

```python
# Merchant-facing endpoints
user_id = None  # Shopify merchant auth doesn't provide user_id
```

#### Impact Analysis

| Aspect            | Impact                               | Severity |
| ----------------- | ------------------------------------ | -------- |
| Security Auditing | Cannot trace who performed actions   | HIGH     |
| Compliance        | May violate audit trail requirements | MEDIUM   |
| Debugging         | Harder to troubleshoot issues        | MEDIUM   |
| Analytics         | Lost insights on user behavior       | LOW      |

#### Recommended Solutions

**Option A: Use Shop Identity (Recommended)**

```python
async def create_subscription(
    request: Request,
    plan_request: PlanSelectionRequest,
    shopify_merchant: dict = Depends(get_current_shopify_merchant)
):
    shop = shopify_merchant["shop"]
    store_id = shopify_merchant["store_id"]
    
    # Use shop identity for audit logging
    await audit_service.log_billing_event(
        action="subscription_created",
        store_id=plan_request.store_id,
        user_id=None,  # No individual user
        actor_type="shopify_merchant",
        actor_identifier=shop,  # Use shop domain as identifier
        details={
            "plan_slug": plan_request.plan_slug,
            "auth_method": "shopify_session"
        },
        request=request
    )
```

**Option B: Extract Staff Member from Session Token**

```python
# When session token is properly validated (Gap 1)
token_payload = await verify_shopify_session_token(session_token, shop)
staff_email = token_payload.get("sub")  # Usually staff email

await audit_service.log_billing_event(
    action="subscription_created",
    store_id=plan_request.store_id,
    user_id=None,
    actor_type="shopify_staff",
    actor_identifier=staff_email,  # Individual staff member
    details={...},
    request=request
)
```

#### Files to Modify

* `app/api/v1/endpoints/billing.py` - Update all merchant-facing endpoints

* `app/services/audit_service.py` - Add `actor_type` and `actor_identifier` fields

***

### Gap 4: Rate Limiting - Not Applicable (ACKNOWLEDGED)

**Status:** ⏸️ PAUSED

**Note:** Rate limiting is temporarily disabled per user direction. When re-enabled:

| Endpoint Type      | Rate Limit     | Reasoning                   |
| ------------------ | -------------- | --------------------------- |
| Admin (JWT)        | 100 req/min    | Protect against brute force |
| Merchant (Shopify) | 1000 req/min   | Normal usage patterns       |
| API Key            | Per-key config | Based on plan tier          |

***

### Gap 5: Missing Documentation Updates (MEDIUM PRIORITY)

**Severity:** 🟡 MEDIUM

#### Documentation Checklist

**API Documentation (OpenAPI/Swagger):**

* [ ] Update endpoint auth requirements

* [ ] Document new headers (X-Shopify-Session-Token)

* [ ] Add authentication error responses

* [ ] Document role-based access

**README Updates:**

* [ ] Authentication architecture diagram

* [ ] Setup instructions for admin users

* [ ] Environment variable reference

* [ ] Migration guide for frontend developers

**Integration Guide:**

* [ ] Shopify embedded app integration

* [ ] Admin dashboard setup

* [ ] API key generation instructions

***

### Gap 6: Create Separate Users Table for Admin/Internal Users (HIGH PRIORITY)

**Severity:** 🔴 HIGH
**Status:** ✅ DECISION MADE - Create dedicated `users` table

#### Schema Design

```sql
-- users table for admin/internal users
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    phone VARCHAR(20),
    hashed_password VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    role VARCHAR(50) DEFAULT 'user',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    last_login_at TIMESTAMP WITH TIME ZONE,
    
    -- Constraints
    CONSTRAINT valid_email CHECK (email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'),
    CONSTRAINT valid_role CHECK (role IN ('admin', 'owner', 'billing_admin', 'support', 'user'))
);

-- Indexes for performance
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_role ON users(role);
CREATE INDEX idx_users_is_active ON users(is_active);
CREATE INDEX idx_users_created_at ON users(created_at);

-- Trigger for updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
```

#### Role Definitions

| Role            | Permissions           | Use Case              |
| --------------- | --------------------- | --------------------- |
| `admin`         | Full system access    | System administrators |
| `owner`         | Business owner access | Company owners        |
| `billing_admin` | Billing and refunds   | Finance team          |
| `support`       | Customer support      | Support staff         |
| `user`          | Read-only access      | View-only users       |

#### Implementation Tasks

**1. Create Alembic Migration**

```bash
# Create migration
cd backend
alembic revision -m "create_users_table"

# Edit generated file: alembic/versions/xxx_create_users_table.py
```

**2. Update DatabaseService**

```python
# Add to app/services/database_service.py

@staticmethod
async def get_user_by_id(user_id: UUID) -> Optional[Dict[str, Any]]:
    """Get user by ID"""
    with Session(DatabaseService.get_engine()) as session:
        result = session.execute(
            text("""
                SELECT id, email, first_name, last_name, phone,
                       is_active, role, created_at, updated_at, last_login_at
                FROM users
                WHERE id = :user_id
            """),
            {"user_id": str(user_id)}
        )
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "email": row[1],
                "first_name": row[2],
                "last_name": row[3],
                "phone": row[4],
                "is_active": row[5],
                "role": row[6],
                "created_at": row[7],
                "updated_at": row[8],
                "last_login_at": row[9]
            }
        return None

@staticmethod
def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Get user by email (synchronous for auth_service)"""
    with Session(DatabaseService.get_engine()) as session:
        result = session.execute(
            text("""
                SELECT id, email, first_name, last_name, phone,
                       is_active, role, created_at, updated_at, last_login_at,
                       hashed_password
                FROM users
                WHERE email = :email
            """),
            {"email": email.lower().strip()}
        )
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "email": row[1],
                "first_name": row[2],
                "last_name": row[3],
                "phone": row[4],
                "is_active": row[5],
                "role": row[6],
                "created_at": row[7],
                "updated_at": row[8],
                "last_login_at": row[9],
                "hashed_password": row[10]
            }
        return None

@staticmethod
async def create_user(user_data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new user"""
    with Session(DatabaseService.get_engine()) as session:
        result = session.execute(
            text("""
                INSERT INTO users (email, first_name, last_name, phone,
                                  hashed_password, is_active, role, created_at)
                VALUES (:email, :first_name, :last_name, :phone,
                       :hashed_password, :is_active, :role, NOW())
                RETURNING id, email, first_name, last_name, phone,
                         is_active, role, created_at
            """),
            {
                "email": user_data["email"].lower().strip(),
                "first_name": user_data.get("first_name"),
                "last_name": user_data.get("last_name"),
                "phone": user_data.get("phone"),
                "hashed_password": user_data["hashed_password"],
                "is_active": user_data.get("is_active", True),
                "role": user_data.get("role", "user")
            }
        )
        row = result.fetchone()
        session.commit()
        return {
            "id": str(row[0]),
            "email": row[1],
            "first_name": row[2],
            "last_name": row[3],
            "phone": row[4],
            "is_active": row[5],
            "role": row[6],
            "created_at": row[7]
        }
```

**3. Create Admin User Script**

```python
# scripts/create_admin_user.py
import asyncio
import getpass
from uuid import UUID
from app.services.database_service import db_service
from app.services.auth_service import auth_service

async def create_admin_user():
    print("=== Create Admin User ===\n")
    
    email = input("Email: ").strip()
    first_name = input("First Name: ").strip()
    last_name = input("Last Name: ").strip()
    
    # Validate role
    print("\nAvailable roles: admin, owner, billing_admin, support, user")
    role = input("Role [admin]: ").strip() or "admin"
    
    # Get password securely
    while True:
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm Password: ")
        if password == confirm:
            break
        print("Passwords don't match. Try again.\n")
    
    # Hash password
    hashed_password = auth_service.get_password_hash(password)
    
    # Create user
    try:
        user = await db_service.create_user({
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            "hashed_password": hashed_password,
            "is_active": True,
            "role": role
        })
        print(f"\n✅ User created successfully!")
        print(f"ID: {user['id']}")
        print(f"Email: {user['email']}")
        print(f"Role: {user['role']}")
    except Exception as e:
        print(f"\n❌ Error creating user: {e}")

if __name__ == "__main__":
    asyncio.run(create_admin_user())
```

**4. Test JWT Authentication**

```bash
# Run tests
pytest tests/test_admin_auth.py -v
```

***

### Gap 7: No Fallback for Missing Shop Parameter (LOW PRIORITY)

**Severity:** 🟢 LOW

#### Current Implementation

```python
if not shop:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Shop domain is required",
        headers={"WWW-Authenticate": "ShopifySession"}
    )
```

#### Recommended Improvement

```python
if not shop:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=(
            "Shop domain is required. "
            "Provide 'shop' query parameter (e.g., ?shop=example.myshopify.com) "
            "or ensure request comes from Shopify Admin with valid session token."
        ),
        headers={"WWW-Authenticate": "ShopifySession"}
    )
```

***

### Gap 8: Unused Imports and Code (LOW PRIORITY)

**Severity:** 🟢 LOW

#### Current Implementation

```python
import hmac
import hashlib
```

#### Recommended Action

Remove unused imports or implement HMAC validation for Shopify session tokens.

```python
# Option 1: Remove unused imports
# (Delete the import lines)

# Option 2: Use for Shopify token validation (if needed)
# Currently not needed as we use PyJWT for token validation
```

#### Files to Modify

* `app/api/deps.py` - Remove unused imports

***

## Risk Assessment

### Security Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Shop impersonation (Gap 1) | HIGH | HIGH | Implement session token validation |
| CSRF attacks (Gap 2) | MEDIUM | MEDIUM | Remove CSRF exemptions |
| Audit trail gaps (Gap 3) | MEDIUM | MEDIUM | Add actor tracking to audit logs |
| Admin auth bypass (Gap 6) | LOW | HIGH | Create users table with proper auth |

### Operational Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Migration downtime | LOW | MEDIUM | Deploy in phases, test thoroughly |
| Frontend compatibility | MEDIUM | MEDIUM | Update frontend auth handling |
| Admin user lockout | LOW | HIGH | Create initial admin before deployment |

### Compliance Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Incomplete audit logs | MEDIUM | MEDIUM | Implement actor tracking |
| Missing access controls | LOW | HIGH | Role-based access control |

***

## Implementation Roadmap

### Phase 1: Foundation (Week 1)

**Priority:** 🔴 CRITICAL

**Tasks:**
- [ ] Create Alembic migration for `users` table
- [ ] Add user methods to DatabaseService
- [ ] Create admin user creation script
- [ ] Test database operations

**Deliverables:**
- Users table in database
- Admin user created
- DatabaseService updated

**Dependencies:** None

### Phase 2: Security (Week 1-2)

**Priority:** 🔴 CRITICAL

**Tasks:**
- [ ] Implement Shopify session token validation
- [ ] Add Shopify public key fetching/caching
- [ ] Update `verify_shopify_session()` function
- [ ] Fix CSRF exemptions in main.py

**Deliverables:**
- Secure Shopify session authentication
- CSRF protection enabled for billing endpoints

**Dependencies:** Phase 1

### Phase 3: Integration (Week 2)

**Priority:** 🟡 MEDIUM

**Tasks:**
- [ ] Update audit logging for shop identity
- [ ] Test complete authentication flow
- [ ] Update API documentation
- [ ] Create integration guide

**Deliverables:**
- Complete audit trail
- Updated documentation
- Tested authentication flow

**Dependencies:** Phase 2

### Phase 4: Cleanup (Week 3)

**Priority:** 🟢 LOW

**Tasks:**
- [ ] Remove unused imports
- [ ] Improve error messages
- [ ] Code review and refactoring
- [ ] Performance optimization

**Deliverables:**
- Clean codebase
- Better error messages
- Optimized performance

**Dependencies:** Phase 3

### Timeline

```
Week 1: [Foundation][Security      ]
Week 2: [Security  ][Integration   ]
Week 3: [Integration][Cleanup      ]
```

***

## Testing Strategy

### Unit Tests

**Authentication Functions:**

```python
# tests/test_auth.py

class TestGetCurrentUser:
    async def test_valid_token_returns_user(self):
        """Test valid JWT token returns user data"""
        pass
    
    async def test_expired_token_raises_401(self):
        """Test expired token raises 401"""
        pass
    
    async def test_invalid_token_raises_401(self):
        """Test invalid token raises 401"""
        pass
    
    async def test_inactive_user_raises_403(self):
        """Test inactive user raises 403"""
        pass

class TestRequireAdminUser:
    async def test_admin_role_succeeds(self):
        """Test admin role passes"""
        pass
    
    async def test_non_admin_role_raises_403(self):
        """Test non-admin role raises 403"""
        pass

class TestVerifyShopifySession:
    async def test_valid_session_returns_merchant(self):
        """Test valid session returns merchant data"""
        pass
    
    async def test_invalid_token_raises_401(self):
        """Test invalid session token raises 401"""
        pass
    
    async def test_missing_shop_raises_401(self):
        """Test missing shop parameter raises 401"""
        pass
```

### Integration Tests

**End-to-End Authentication Flow:**

```python
# tests/integration/test_auth_flow.py

class TestAdminAuthFlow:
    async def test_admin_login_and_access(self):
        """Test complete admin login and endpoint access"""
        pass
    
    async def test_admin_access_denied_without_token(self):
        """Test admin endpoints reject requests without token"""
        pass

class TestMerchantAuthFlow:
    async def test_merchant_session_auth(self):
        """Test merchant can access billing endpoints"""
        pass
    
    async def test_merchant_cannot_access_admin_endpoints(self):
        """Test merchant cannot access admin endpoints"""
        pass
```

### Security Tests

**Penetration Testing:**

- [ ] Attempt shop impersonation without valid session token
- [ ] Attempt CSRF attack on billing endpoints
- [ ] Attempt admin endpoint access without admin role
- [ ] Test token expiration handling
- [ ] Test SQL injection in user lookup

### Load Tests

**Authentication Performance:**

- [ ] Test JWT validation under load
- [ ] Test Shopify session validation under load
- [ ] Test database connection pooling
- [ ] Test public key caching performance

### Test Coverage Requirements

| Component | Coverage Target |
|-----------|-----------------|
| deps.py | 90% |
| auth_service.py | 85% |
| database_service.py (user methods) | 90% |
| billing.py (auth sections) | 80% |

***

## Appendix

### A. Environment Variables

```bash
# JWT Configuration
SECRET_KEY=<random_secret_key>
ACCESS_TOKEN_EXPIRE_MINUTES=30

# Shopify Configuration
SHOPIFY_APP_CLIENT_ID=<shopify_app_client_id>
SHOPIFY_API_KEY=<shopify_api_key>
SHOPIFY_API_SECRET=<shopify_api_secret>

# API Keys
AI_SERVICE_API_KEY=<min_32_chars>
ADMIN_API_KEY=<min_32_chars>

# Database
DATABASE_URL=postgresql://user:pass@localhost/dbname
```

### B. API Endpoints Reference

**Admin Endpoints (JWT Required):**

| Endpoint | Method | Auth Header | Roles |
|----------|--------|-------------|-------|
| `/billing/admin/refund-requests/{id}/approve` | POST | `Authorization: Bearer <token>` | admin, owner, billing_admin |
| `/billing/admin/refund-requests/{id}/reject` | POST | `Authorization: Bearer <token>` | admin, owner, billing_admin |
| `/users/me` | GET | `Authorization: Bearer <token>` | Any authenticated user |

**Merchant Endpoints (Shopify Session Required):**

| Endpoint | Method | Query Param |
|----------|--------|-------------|
| `/billing/subscribe` | POST | `?shop=example.myshopify.com` |
| `/billing/stores/{id}/upgrade` | POST | `?shop=example.myshopify.com` |
| `/billing/stores/{id}/downgrade` | POST | `?shop=example.myshopify.com` |
| `/billing/stores/{id}/refunds` | POST | `?shop=example.myshopify.com` |

**Service Endpoints (API Key Required):**

| Endpoint | Method | Header |
|----------|--------|--------|
| `/webhooks/*` | POST | `X-API-Key: <key>` |
| `/events/*` | POST | `X-API-Key: <key>` |
| `/ai/*` | POST | `X-API-Key: <key>` |

### C. Migration Checklist

**Before Deployment:**

- [ ] Users table created
- [ ] Initial admin user created
- [ ] Shopify session token validation implemented
- [ ] CSRF exemptions updated
- [ ] All tests passing
- [ ] Documentation updated
- [ ] Environment variables configured

**During Deployment:**

- [ ] Deploy database migration
- [ ] Deploy code changes
- [ ] Verify admin authentication
- [ ] Verify merchant authentication
- [ ] Monitor error logs

**After Deployment:**

- [ ] Test all authentication flows
- [ ] Verify audit logs
- [ ] Monitor performance
- [ ] Update runbooks

### D. Troubleshooting Guide

**Issue: Admin login fails**

```
Solution:
1. Check users table exists
2. Verify admin user exists: SELECT * FROM users WHERE role = 'admin';
3. Check SECRET_KEY environment variable
4. Verify JWT token format
```

**Issue: Shopify session validation fails**

```
Solution:
1. Check SHOPIFY_APP_CLIENT_ID is set
2. Verify Shopify public key is accessible
3. Check session token is being sent in header
4. Verify token hasn't expired
```

**Issue: CSRF errors on billing endpoints**

```
Solution:
1. Check CSRF cookie is being set
2. Verify X-CSRF-Token header is included
3. Check cookie SameSite and Secure settings
4. Ensure frontend extracts token correctly
```

### E. References

- [Shopify Session Tokens](https://shopify.dev/docs/apps/auth/oauth/session-tokens)
- [FastAPI Security](https://fastapi.tiangolo.com/tutorial/security/)
- [OWASP CSRF Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [JWT Best Practices](https://tools.ietf.org/html/rfc8725)

***

## Document History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-04-20 | AI Assistant | Initial comprehensive analysis |

***

## Approval

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Technical Lead | | | |
| Security Lead | | | |
| Product Owner | | | |
