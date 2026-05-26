# Tenant Onboarding API

This document describes the tenant onboarding API endpoint that allows creating new tenants along with their initial admin users.

## Endpoint

**POST** `/api/v1/tenants/onboard`

## Description

Creates a new tenant, sets up the tenant with the specified plan, and creates an initial admin user for the tenant.

## Request Body

```json
{
  "tenant_name": "string",
  "admin_email": "string",
  "admin_password": "string",
  "plan_id": "string", // Optional, defaults to "starter"
  "region": "string"   // Optional
}
```

### Fields

- `tenant_name` (required): The name of the tenant organization
- `admin_email` (required): Email address for the initial admin user
- `admin_password` (required): Password for the initial admin user
- `plan_id` (optional): The plan ID for the tenant (default: "starter")
- `region` (optional): The region where the tenant's data will be stored

## Response

```json
{
  "tenant": {
    "id": "integer",
    "name": "string",
    "plan_id": "string",
    "region": "string",
    "config_json": "object",
    "created_at": "datetime"
  },
  "admin_user": {
    "id": "integer",
    "email": "string",
    "role": "string",
    "tenant_id": "integer",
    "is_active": "boolean",
    "created_at": "datetime"
  },
  "message": "string"
}
```

## Example Request

```bash
curl -X POST "http://localhost:8000/api/v1/tenants/onboard" \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_name": "Acme Corporation",
    "admin_email": "admin@acme.com",
    "admin_password": "securePassword123",
    "plan_id": "starter",
    "region": "us-east-1"
  }'
```

## Example Response

```json
{
  "tenant": {
    "id": 1,
    "name": "Acme Corporation",
    "plan_id": "starter",
    "region": "us-east-1",
    "config_json": {
      "from_email": "noreply@acme-corporation.yona.marketing"
    },
    "created_at": "2023-06-15T10:30:00"
  },
  "admin_user": {
    "id": 1,
    "email": "admin@acme.com",
    "role": "admin",
    "tenant_id": 1,
    "is_active": true,
    "created_at": "2023-06-15T10:30:00"
  },
  "message": "Tenant onboarded successfully"
}
```

## Available Plans

- `starter` - Starter Plan ($29/month)
- `professional` - Professional Plan ($99/month)
- `enterprise` - Enterprise Plan ($299/month)

## Error Responses

- `400 Bad Request`: Invalid request data
- `500 Internal Server Error`: Failed to create tenant or user