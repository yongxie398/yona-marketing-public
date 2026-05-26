# Supabase Setup Guide

## Finding Your Supabase Project URL

When you create a Supabase project, the project URL is displayed prominently in the dashboard. Here's how to find it:

### 1. In the Supabase Dashboard

1. Go to [https://app.supabase.com](https://app.supabase.com)
2. Sign in to your account
3. Select your project from the project list
4. On the project dashboard, you'll see your project URL at the top:
   ```
   https://[your-project-ref].supabase.co
   ```

### 2. In Project Settings

1. In your project dashboard, click on the "Settings" icon in the left sidebar
2. Go to "API" settings
3. Under "Project Configuration", you'll see:
   - Project URL
   - Project API keys

### 3. Example Project URL

Your Supabase project URL will look like this:
```
https://abcdefghijklmnopqrst.supabase.co
```

## Configuration in AI Revenue Agent

### Environment Variables

To configure Supabase in the Core AI Marketing & Sales Service, you need to set these environment variables:

```bash
# Supabase configuration
SUPABASE_URL=https://abcdefghijklmnopqrst.supabase.co
# SUPABASE_KEY accepts both legacy JWT service_role keys and new sb_secret_... service role keys
SUPABASE_KEY=your-service-role-key
```

### Connection Pooling with Supavisor

Yona Marketing supports Supabase's built-in connection pooling through Supavisor:

#### Transaction Mode (Recommended for Serverless)
- Port: 6543
- Ideal for serverless functions and temporary connections
- Shares database connections among multiple clients
- Connection string format:
```
postgres://postgres.[PROJECT_REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres
```

#### Session Mode (Recommended for Persistent Connections)
- Port: 5432
- Ideal for long-lasting connections
- Assigns exclusive database connection to each client
- Connection string format:
```
postgres://postgres.[PROJECT_REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:5432/postgres
```

#### Direct Connection (No Pooling)
- Port: 5432
- Direct connection to database
- Connection string format:
```
postgresql://postgres:[YOUR-PASSWORD]@db.[PROJECT_REF].supabase.co:5432/postgres
```

### In Development

For local development, you can set these in a `.env` file in the backend directory:

```bash
# backend/.env
SUPABASE_URL=https://abcdefghijklmnopqrst.supabase.co
# SUPABASE_KEY accepts both legacy JWT and new sb_secret_... service role keys
SUPABASE_KEY=sb_secret_...
```

### In Production (Render)

When deploying to Render, set these as environment variables in your Render dashboard:

1. Go to your Render dashboard
2. Select your web service
3. Go to "Environment" tab
4. Add the environment variables:
   - Key: `SUPABASE_URL`, Value: your project URL
   - Key: `SUPABASE_KEY`, Value: your service role key

## Supabase Keys

### API Key Types

Supabase now supports both legacy and new API key formats:

| Type | Format | Use Case |
|------|--------|----------|
| Legacy Service Role Key | JWT (`eyJhbG...`) | Server-side operations (backend) |
| New Service Role Key | `sb_secret_...` | Server-side operations (backend) — replaces legacy service_role |
| Legacy Anon Key | JWT (`eyJhbG...`) | Client-side operations (frontend) |
| New Publishable Key | `sb_publishable_...` | Client-side operations (frontend) — replaces legacy anon |

For backend operations, use either the **Legacy Service Role Key** or the **New Service Role Key** (`sb_secret_...`). Both are accepted by `SUPABASE_KEY`.

You can find all keys in your Supabase project settings under **API Keys**.

## Troubleshooting

### Common Issues

1. **"Project URL not found"**
   - Make sure you've copied the complete URL including `https://`
   - Check that the project reference is correct

2. **"Invalid API key"**
   - Make sure you're using the Service Role key for backend operations
   - Check that the key hasn't expired

3. **"Connection refused"**
   - Verify your project URL is correct
   - Check your internet connection
   - Ensure Supabase isn't down for maintenance

### Testing Connection

You can test your Supabase connection with this simple Python script:

```python
from supabase import create_client

url = "https://your-project-ref.supabase.co"
# Use either legacy JWT service_role key or new sb_secret_... service role key
key = "sb_secret_..."

supabase = create_client(url, key)

# Test connection
try:
    response = supabase.table("tenants").select("*").execute()
    print("Connection successful!")
    print(response.data)
except Exception as e:
    print(f"Connection failed: {e}")
```

## Hybrid Database Strategy

The AI Revenue Agent uses a hybrid database approach:

- **Development**: Local PostgreSQL database
- **Production**: Supabase PostgreSQL database

This allows for cost-effective development while leveraging Supabase's features in production. The database schema includes commerce-specific tables for storing event data, customer behavior profiles, and revenue attribution.

### Switching Between Database Strategies

Set the `USE_SUPABASE` environment variable:

```bash
# For development (use local PostgreSQL)
USE_SUPABASE=false

# For production (use Supabase)
USE_SUPABASE=true
```

## Connection Pooling Best Practices

### For Serverless Applications
Use Transaction Mode with Supavisor:
- Set connection string to use port 6543
- Reduces idle connection overhead
- Shares connections among multiple clients

### For Persistent Applications
Use Session Mode with Supavisor:
- Set connection string to use port 5432
- Provides dedicated connections
- Better for long-running operations

### Monitoring Connection Usage
- Check Supabase dashboard for connection metrics
- Monitor for connection leaks
- Adjust pool sizes based on usage patterns

## Next Steps

1. Create your Supabase project
2. Find your project URL and API keys
3. Configure the environment variables
4. Test the connection
5. Deploy your application

For more information about Supabase, visit the [official documentation](https://supabase.com/docs).