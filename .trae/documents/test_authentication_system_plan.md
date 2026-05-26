# Test Authentication System Plan

## Objective
Test the complete authentication system using the local development database with real environment variables (no mocking).

## Environment Setup
- **Database**: Local PostgreSQL (as configured in DATABASE_URL)
- **Shopify App Client ID**: 957d350e996bcddb2b4f243ea446a9ac (from .env)
- **Admin User**: yongxie398@gmail.com / changeme123!

## Test Scenarios

### 1. Admin JWT Authentication Test
**Purpose**: Verify admin users can log in and access protected endpoints.

**Steps**:
1. Test login endpoint with admin credentials
2. Verify JWT token is returned
3. Test accessing admin-only endpoint with valid token
4. Test accessing admin endpoint without token (should fail)
5. Test accessing admin endpoint with invalid token (should fail)

**Expected Results**:
- Login returns valid JWT token
- Admin endpoints accessible with valid token
- 401/403 errors for missing/invalid tokens

### 2. Database User Verification Test
**Purpose**: Verify the admin user exists in database with correct attributes.

**Steps**:
1. Query users table for yongxie398@gmail.com
2. Verify user has admin role
3. Verify user is active
4. Verify password hash exists

**Expected Results**:
- User exists with correct email
- Role is 'admin'
- is_active is True
- hashed_password is not null

### 3. Shopify Session Token Validation Test
**Purpose**: Verify Shopify session token validation is properly configured.

**Steps**:
1. Test the JWKS client initialization
2. Verify SHOPIFY_APP_CLIENT_ID is loaded from environment
3. Test token validation function with invalid token (should reject)
4. Test token validation function with expired token (should reject)

**Expected Results**:
- JWKS client initializes without errors
- SHOPIFY_APP_CLIENT_ID is properly set
- Invalid tokens are rejected with 401

### 4. API Endpoints Authentication Test
**Purpose**: Test that endpoints properly enforce authentication.

**Steps**:
1. Test GET /users/me without token (should fail)
2. Test POST /billing/admin/refund-requests/{id}/approve without token (should fail)
3. Test merchant-facing endpoints (should require shop parameter)
4. Test API key endpoints (should require X-API-Key header)

**Expected Results**:
- Protected endpoints return 401 without authentication
- Endpoints accept valid authentication
- Proper error messages are returned

### 5. CSRF Protection Test
**Purpose**: Verify CSRF protection is active for billing endpoints.

**Steps**:
1. Test that /api/v1/billing/ is no longer in CSRF exempt paths
2. Verify POST requests to billing endpoints require CSRF token
3. Test that exempt paths (webhooks, health) still work without CSRF

**Expected Results**:
- Billing endpoints require CSRF token
- Exempt paths work without CSRF token
- Proper 403 errors for missing CSRF tokens

## Test Execution Steps

1. **Start the backend server** (if not running)
2. **Run database connectivity test**
3. **Run admin authentication tests**
4. **Run Shopify session validation tests**
5. **Run endpoint authentication tests**
6. **Run CSRF protection tests**

## Success Criteria

- All authentication mechanisms work as expected
- Admin user can log in and access protected endpoints
- Shopify session validation is properly configured
- CSRF protection is active for appropriate endpoints
- All tests pass without mocking (using real database)
