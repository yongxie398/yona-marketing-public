# Core AI Marketing & Sales Service Deployment Guide

## Overview

This guide covers the deployment process for the Core AI Marketing & Sales Service, the AI-powered backend that handles decision-making, event processing, and revenue recovery for the AI Revenue Agent for E-commerce. This service processes commerce events from various external platforms, makes AI-driven decisions, and executes revenue recovery campaigns.

## Prerequisites

- Python 3.9+
- Node.js 18+
- Docker (optional but recommended)
- Shopify Partner Account
- Supabase account
- Render account

## Development Setup

### 1. Backend Setup

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export DATABASE_URL="postgresql://user:password@localhost:5432/yona_marketing"
export SUPABASE_URL="your_supabase_url"
# SUPABASE_KEY accepts both legacy JWT service_role keys and new sb_secret_... service role keys
export SUPABASE_KEY="your_supabase_key"
export OPENAI_API_KEY="your_openai_key"  # Optional for dev
export SECRET_KEY="your_secret_key"

# Run development server
uvicorn app.main:app --reload
```

### 2. Frontend Setup

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Set environment variables
export NEXT_PUBLIC_API_URL="http://localhost:8000"

# Run development server
npm run dev
```

## Supabase Configuration

### 1. Database Setup

1. Create a new Supabase project
2. Run the database migration scripts
3. Set up Row Level Security (RLS) policies
4. Configure authentication providers

### 2. Storage Setup

1. Create storage buckets for:
   - Tenant logos
   - Generated content
   - User uploads

### 3. Authentication Setup

1. Enable email/password authentication
2. Configure OAuth providers (Google, Facebook)
3. Set up JWT secrets

### 4. Connection Pooling with Supavisor

Yona Marketing supports Supabase's built-in connection pooling through Supavisor:

#### Transaction Mode (Serverless)
- Port: 6543
- Ideal for serverless functions and temporary connections
- Shares database connections among multiple clients
- Connection string format:
```
postgres://postgres.[PROJECT_REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres
```

#### Session Mode (Persistent)
- Port: 5432
- Ideal for long-lasting connections
- Assigns exclusive database connection to each client
- Connection string format:
```
postgres://postgres.[PROJECT_REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:5432/postgres
```

#### Configuration in Render
When deploying to Render, set these environment variables in your Render dashboard:

1. Go to your Render dashboard
2. Select your web service
3. Go to "Environment" tab
4. Add the environment variables:
   - Key: `SUPABASE_URL`, Value: your pooler connection string
   - Key: `SUPABASE_KEY`, Value: your service role key

## Render Deployment

### 1. Backend Deployment

1. Fork the repository to your GitHub account
2. Log in to Render
3. Click "New+" and select "Web Service"
4. Connect your GitHub repository
5. Configure the service:
   - Name: ai-revenue-agent-backend
   - Region: Choose the closest region
   - Branch: main
   - Root Directory: backend
   - Environment: Python 3
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
6. Add environment variables:
   - `SUPABASE_URL`: Your Supabase URL (with pooling if desired)
   - `SUPABASE_KEY`: Your Supabase service role key
   - `SECRET_KEY`: Your secret key
   - `USE_SUPABASE`: true
   - `SHOPIFY_API_KEY`: Your Shopify app API key
   - `SHOPIFY_API_SECRET`: Your Shopify app API secret
   - `SHOPIFY_APP_URL`: Your app's public URL
   - `SHOPIFY_REDIRECT_URI`: Your app's OAuth redirect URI
7. Click "Create Web Service"

### 2. Frontend Deployment

1. In Render, click "New+" and select "Static Site"
2. Connect your GitHub repository
3. Configure the service:
   - Name: ai-revenue-agent-frontend
   - Region: Choose the closest region
   - Branch: main
   - Root Directory: frontend
   - Build Command: `npm run build`
   - Publish Directory: `out`
4. Add environment variables:
   - `NEXT_PUBLIC_API_URL`: Your backend API URL
   - `NEXT_PUBLIC_SHOPIFY_APP_URL`: Your Shopify app URL
   - `NEXT_PUBLIC_SHOPIFY_API_KEY`: Your Shopify app API key
5. Click "Create Static Site"

### 3. External Platform Integration

The Core AI Service receives events from various commerce platforms through API endpoints. Platform-specific configuration is handled by external services (e.g., Shopify App Service in yona-marketing-shopify directory):

1. Commerce platforms send events to `/api/v1/events/{platform}/`
2. Events are authenticated using API keys
3. Platform-specific data is normalized and processed
4. Revenue recovery decisions are made based on event data

## Environment Variables

### Backend Variables

```bash
# Supabase Configuration
SUPABASE_URL=your_supabase_url  # Use pooler URL for connection pooling
# SUPABASE_KEY accepts both legacy JWT service_role keys and new sb_secret_... service role keys
SUPABASE_KEY=your_service_role_key
USE_SUPABASE=true
```

# Platform Integration
API_KEY_AUTH_ENABLED=true
DEFAULT_PLATFORM_ADAPTER=generic
EXTERNAL_API_KEY=your_external_api_key
EVENT_PROCESSING_TIMEOUT=30

# Security
SECRET_KEY=your_secret_key

# AI Providers
OPENAI_API_KEY=your_openai_key
DEV_LLM_PROVIDER=ollama
DEV_LLM_MODEL=llama3

# Ollama Cloud (optional)
# DEV_LLM_PROVIDER=ollama-cloud
# OLLAMA_CLOUD_API_KEY=your_ollama_cloud_key
```

### Frontend Variables

```bash
NEXT_PUBLIC_API_URL=your_backend_api_url
NEXT_PUBLIC_SHOPIFY_APP_URL=your_shopify_app_url
NEXT_PUBLIC_SHOPIFY_API_KEY=your_shopify_api_key
```

## Database Migration

### Initial Setup

1. Ensure your Supabase project is created
2. Run the initialization scripts:
   ```bash
   cd backend
   python init_plan_quotas.py
   ```

### Schema Updates

For future schema updates:
1. Create migration scripts
2. Apply migrations in order
3. Test thoroughly in staging

## Monitoring and Logging

### Application Logs

- Render provides built-in logging
- Access logs through Render dashboard
- Set up alerts for critical errors

### Database Monitoring

- Use Supabase dashboard for database metrics
- Monitor connection usage
- Set up alerts for performance issues

### Performance Monitoring

- Track API response times
- Monitor database query performance
- Set up alerts for slow queries

## Backup and Recovery

### Database Backups

- Supabase provides automated backups
- Configure backup retention policies
- Test restoration procedures regularly

### Application Backups

- Use GitHub for code versioning
- Export critical data regularly
- Document recovery procedures

### Recovery Procedures

- Documented recovery steps
- Regular disaster recovery drills
- Backup integrity verification

## Scaling Considerations

### Horizontal Scaling

- Load balancer distribution
- Database read replicas
- Caching layers
- CDN for static assets

### Vertical Scaling

- Memory and CPU allocation
- Database instance sizing
- Storage capacity planning

### Auto-scaling

- Request-based scaling
- Queue depth-based scaling
- Time-based scaling for predictable loads

## Cost Optimization

### Infrastructure Costs

- Right-size instances
- Use spot instances where possible
- Implement resource quotas
- Monitor and alert on cost overruns

### AI Costs

- Model tiering strategy
- Caching frequently used responses
- Batch processing non-critical tasks
- Usage quotas per tenant

### Database Costs

- Connection pooling (Supavisor)
- Query optimization
- Indexing strategies
- Archive old data

## Maintenance Procedures

### Regular Maintenance

- Dependency updates
- Security patches
- Performance tuning
- Data cleanup

### Scheduled Downtime

- Plan maintenance windows
- Communicate with users
- Minimize impact duration

## Troubleshooting

### Common Issues

1. **Database Connection Failures**
   - Check connection strings
   - Verify network access
   - Review connection limits
   - Confirm Supavisor configuration

2. **Authentication Issues**
   - Check JWT configuration
   - Verify secret keys
   - Review user permissions

3. **AI Generation Failures**
   - Check API keys
   - Review rate limits
   - Verify model availability

### Diagnostic Tools

- Supabase SQL editor for database queries
- Render logs for application issues
- Browser developer tools for frontend debugging

## Security Considerations

### Data Protection

- Encrypt sensitive data
- Use parameterized queries
- Implement proper access controls
- Regular security audits

### Network Security

- Use HTTPS everywhere
- Implement CORS policies
- Restrict database access
- Monitor for suspicious activity

### Platform Integration Security

- Validate API keys for all external platform events
- Implement rate limiting to prevent abuse
- Use HTTPS for all external communications
- Validate and sanitize all incoming event data
- Implement tenant isolation for multi-tenancy

### Compliance

- GDPR compliance measures
- Data retention policies
- Audit logging
- User consent management
- Shopify App Store requirements