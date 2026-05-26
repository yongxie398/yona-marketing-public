# Railway Deployment Guide

This guide explains how to deploy the Yona Marketing backend with separate API and Scheduler services on Railway.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Railway Project                        │
│                                                             │
│  ┌─────────────────────┐    ┌─────────────────────┐        │
│  │   Backend API       │    │  Scheduler Runner   │        │
│  │   (Web Service)     │    │  (Worker Service)   │        │
│  │                     │    │                     │        │
│  │  uvicorn app.main   │    │  scheduler_runner   │        │
│  │  --host 0.0.0.0     │    │  health: /health    │        │
│  │  --port $PORT       │    │  port: 8081         │        │
│  └──────────┬──────────┘    └──────────┬──────────┘        │
│             │                          │                   │
│             └──────────┬───────────────┘                   │
│                        │                                   │
│              ┌─────────▼──────────┐                        │
│              │   Supabase DB      │                        │
│              │   (PostgreSQL)     │                        │
│              └────────────────────┘                        │
└─────────────────────────────────────────────────────────────┘
```

## Configuration Files

| Service | Railway Config | Dockerfile |
|---------|---------------|------------|
| Backend API | `railway.toml` | `backend/Dockerfile` |
| Scheduler Runner | `railway.scheduler.toml` | `backend/Dockerfile.scheduler` |

## Deployment Steps

### 1. Create Railway Project

1. Go to [Railway Dashboard](https://railway.app/dashboard)
2. Click "New Project"
3. Select "Deploy from GitHub repo"
4. Choose your repository

### 2. Deploy Backend API Service

1. In your Railway project, click "New Service"
2. Select "GitHub Repo"
3. Choose the same repository
4. Configure the service:

**Settings:**
- **Service Name**: `backend-api`
- **Root Directory**: `yona-marketing/backend`
- **Start Command**: `python start.py` (uses `railway.toml`)

**Environment Variables:**
```
# Database (Supabase)
DATABASE_URL=postgresql://postgres.[PROJECT_REF]:[PASSWORD]@aws-1-us-east-1.pooler.supabase.com:5432/postgres

# AI Service
AI_SERVICE_API_KEY=your_api_key_here
OPENAI_API_KEY=sk-...

# Email (AWS SES)
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
DEFAULT_FROM_EMAIL=noreply@yonamark.com

# Shopify
SHOPIFY_API_KEY=...
SHOPIFY_API_SECRET=...

# Other
SECRET_KEY=your_secret_key_here
BACKEND_CORS_ORIGINS=["https://your-frontend-url.com"]
SCHEDULER_STANDALONE_MODE=true
```

**Health Check:**
- **Healthcheck Path**: `/api/v1/health`
- **Healthcheck Timeout**: 100 seconds

### 3. Deploy Scheduler Service

1. Click "New Service" again
2. Select "GitHub Repo"
3. Choose the same repository
4. Configure the service:

**Settings:**
- **Service Name**: `scheduler-runner`
- **Root Directory**: `yona-marketing/backend`
- **Start Command**: `python scheduler_runner.py`

**IMPORTANT:** You MUST override the start command in the Railway dashboard to `python scheduler_runner.py`. The default `railway.toml` points to `python start.py` (the API server). The scheduler service should use `railway.scheduler.toml` instead, which configures the correct Dockerfile and start command.

**To use `railway.scheduler.toml`:**
- In the Railway dashboard, go to the scheduler service Settings
- Under "Config", set the configuration file to `railway.scheduler.toml`
- Alternatively, manually set the Start Command to `python scheduler_runner.py`

**Environment Variables:**
Use the same environment variables as the backend API service, with these additions/changes:

```
# Scheduler-specific variables
SCHEDULER_STANDALONE_MODE=true
CAMPAIGN_SCHEDULER_INTERVAL=60
EXPERIMENT_AUTO_COMPLETE_INTERVAL=300
SUBSCRIPTION_SYNC_INTERVAL=300
SCHEDULER_HEALTH_PORT=8081
```

**Health Check:**
- **Healthcheck Path**: `/health`
- **Healthcheck Timeout**: 60 seconds

**Note:** The scheduler exposes a lightweight health check server on port 8081 (configurable via `SCHEDULER_HEALTH_PORT`). If Railway assigns a `PORT` environment variable, the scheduler will use that instead.

### 4. Configure Health Checks

**Backend API:**
- **Healthcheck Path**: `/api/v1/health`
- **Healthcheck Timeout**: 100 seconds

**Scheduler Runner:**
- **Healthcheck Path**: `/health`
- **Healthcheck Timeout**: 60 seconds
- The scheduler also exposes `/ready` for readiness probes

### 5. Scaling Considerations

**Backend API:**
- Scale horizontally based on CPU/memory usage
- Railway automatically load balances multiple instances

**Scheduler Runner:**
- Run as a single instance (singleton)
- Multiple instances would cause duplicate email sends
- Railway's "Deploy" settings should have max 1 instance

## Monitoring

### Backend API Logs
```
railway logs -s backend-api
```

### Scheduler Logs
```
railway logs -s scheduler-runner
```

## Troubleshooting

### Scheduler Running API Server Instead of Scheduler

If the scheduler logs show `Uvicorn running on http://0.0.0.0:8080` and `Campaign scheduler running in standalone mode - skipping embedded scheduler`, the scheduler service is incorrectly running the API server. Fix:

1. Check the Railway dashboard → scheduler service → Settings → Start Command
2. Ensure it is set to `python scheduler_runner.py` (NOT `python start.py`)
3. Ensure the service uses `Dockerfile.scheduler` (NOT `Dockerfile`)
4. Verify the health check path is `/health` (NOT `/api/v1/health`)

### Scheduler Not Sending Emails
1. Check scheduler logs: `railway logs -s scheduler-runner`
2. Verify `CAMPAIGN_SCHEDULER_INTERVAL` is set (default: 60 seconds)
3. Check that `campaign_execution` table has pending records

### API Not Responding
1. Check API logs: `railway logs -s backend-api`
2. Verify health check endpoint: `/api/v1/health`
3. Check environment variables are set correctly

### Database Connection Issues
1. Verify `DATABASE_URL` is correct
2. Check Supabase connection pool settings
3. Ensure IP allowlist includes Railway's IPs

## Environment Variables Reference

| Variable | API Service | Scheduler | Description |
|----------|-------------|-----------|-------------|
| `DATABASE_URL` | ✅ | ✅ | Supabase PostgreSQL connection |
| `AI_SERVICE_API_KEY` | ✅ | ✅ | API authentication key |
| `OPENAI_API_KEY` | ✅ | ✅ | OpenAI API key |
| `AWS_ACCESS_KEY_ID` | ✅ | ✅ | AWS SES credentials |
| `AWS_SECRET_ACCESS_KEY` | ✅ | ✅ | AWS SES credentials |
| `AWS_REGION` | ✅ | ✅ | AWS region |
| `DEFAULT_FROM_EMAIL` | ✅ | ✅ | Default sender email |
| `SECRET_KEY` | ✅ | ✅ | JWT/encryption secret |
| `SCHEDULER_STANDALONE_MODE` | ✅ (`true`) | ❌ | Disables embedded scheduler in API |
| `CAMPAIGN_SCHEDULER_INTERVAL` | ❌ | ✅ | Scheduler poll interval (seconds) |
| `SCHEDULER_HEALTH_PORT` | ❌ | ✅ | Health check port (default: 8081) |
| `PORT` | ✅ | ⚠️ | Railway assigns this; scheduler uses it if set |

## File Structure

```
yona-marketing/
├── railway.toml                    # Railway config for Backend API
├── railway.scheduler.toml          # Railway config for Scheduler Runner
└── backend/
    ├── Dockerfile                  # Dockerfile for Backend API
    ├── Dockerfile.scheduler        # Dockerfile for Scheduler Runner
    ├── start.py                    # API server entry point
    ├── scheduler_runner.py         # Standalone scheduler entry point
    ├── app/
    │   ├── main.py                 # FastAPI application
    │   └── services/
    │       ├── campaign_scheduler.py
    │       └── ...
    ├── requirements.txt            # Python dependencies
    └── RAILWAY_DEPLOYMENT.md       # This file
```

## Alternative: Single Service with Supervisor

If you prefer running both processes in a single service, use Supervisor:

1. Create `supervisord.conf`:
```ini
[supervisord]
nodaemon=true

[program:api]
command=uvicorn app.main:app --host 0.0.0.0 --port 8000
autorestart=true

[program:scheduler]
command=python scheduler_runner.py
autorestart=true
```

2. Update `railway.toml`:
```toml
[deploy]
startCommand = "supervisord -c supervisord.conf"
```

**Note:** This approach is simpler but less scalable. The scheduler and API share resources.

## Recommended Approach

**Use separate services** for production:
- Better resource isolation
- Independent scaling
- Easier monitoring
- Scheduler can run as a single instance while API scales horizontally
- Each service has its own Dockerfile and Railway configuration
