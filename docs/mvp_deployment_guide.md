# MVP Startup & Deployment Guide

## I. Quick Start Setup

### 1. Environment Configuration

Create `.env` file in backend directory:

```bash
# .env
# Shopify App Credentials
SHOPIFY_CLIENT_ID=your_shopify_client_id
SHOPIFY_CLIENT_SECRET=your_shopify_client_secret

# Application Settings
SECRET_KEY=your_very_secure_secret_key_here
FRONTEND_URL=https://your-frontend-domain.com
BACKEND_URL=https://your-backend-domain.com

# Database
DATABASE_URL=postgresql://user:password@localhost:5432/yona_marketing

# Redis (for caching/background jobs)
REDIS_URL=redis://localhost:6379

# Email Service (for sending campaigns)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your@email.com
SMTP_PASSWORD=your_app_password

# AI Service (OpenAI for MVP)
OPENAI_API_KEY=your_openai_api_key
```

### 2. Database Setup

```bash
# Install PostgreSQL locally or use cloud provider
# Create database
createdb yona_marketing

# Apply MVP schema
psql -d yona_marketing -f mvp_database_schema.sql

# Verify setup
psql -d yona_marketing -c "SELECT COUNT(*) FROM accounts;"
```

### 3. Install Dependencies

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
venv\Scripts\activate  # Windows

# Install requirements
pip install -r requirements.txt
```

### 4. Run Development Server

```bash
# Start backend
uvicorn app.main:app --reload --port 8000

# In another terminal, start frontend
cd ../frontend
npm run dev
```

## II. Shopify App Setup

### 1. Create Shopify Partner Account
1. Go to partners.shopify.com
2. Create partner account
3. Create new app

### 2. Configure App Settings
**App URL:** `https://your-backend.ngrok.io/auth/install`
**Redirection URLs:** 
- `https://your-backend.ngrok.io/auth/install`
- `https://your-frontend-domain.com/dashboard`

**Whitelisted URLs:**
- Your frontend domain
- Your backend domain

### 3. Configure Webhooks
Register these webhooks in your Shopify app:

```
Orders/Create → https://your-backend.ngrok.io/webhooks/orders/create
Orders/Updated → https://your-backend.ngrok.io/webhooks/orders/updated
Customers/Create → https://your-backend.ngrok.io/webhooks/customers/create
Customers/Updated → https://your-backend.ngrok.io/webhooks/customers/updated
Products/Create → https://your-backend.ngrok.io/webhooks/products/create
Products/Updated → https://your-backend.ngrok.io/webhooks/products/updated
```

## III. Local Development with Ngrok

For testing Shopify webhooks locally:

```bash
# Install ngrok
# Download from https://ngrok.com/download

# Start ngrok tunnel
ngrok http 8000

# Use the HTTPS URL ngrok provides for your Shopify app configuration
```

## IV. Production Deployment

### Option 1: Railway (Recommended for MVP)

```bash
# Install Railway CLI
npm install -g @railway/cli

# Login to Railway
railway login

# Create new project
railway init

# Deploy backend
railway up

# Add PostgreSQL database
railway add postgresql

# Set environment variables
railway environment
# Add all your .env variables here

# Deploy frontend (separate project or same)
# Use Vercel/Netlify for frontend hosting
```

### Option 2: Heroku + Supabase

```bash
# Create Heroku app
heroku create your-app-name

# Add PostgreSQL addon
heroku addons:create heroku-postgresql:hobby-dev

# Set environment variables
heroku config:set SHOPIFY_CLIENT_ID=your_id
heroku config:set SECRET_KEY=your_secret

# Deploy
git push heroku main

# Run migrations
heroku run python migrate.py
```

## V. Testing the Setup

### 1. Test Authentication Flow
1. Visit your Shopify app installation URL
2. Install on test store
3. Verify account creation in database:
```sql
SELECT * FROM accounts;
```

### 2. Test Data Sync
1. Ensure webhooks are configured
2. Create test customer/order in Shopify
3. Check if data appears in your database:
```sql
SELECT COUNT(*) FROM customers;
SELECT COUNT(*) FROM orders;
```

### 3. Test Campaign Creation
1. Login to dashboard
2. Create test template
3. Create campaign targeting test customers
4. Send test campaign

## VI. Monitoring & Debugging

### Essential Logs to Monitor

```python
# Add logging to key operations
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Log important events
logger.info(f"Account {account_id} synced {customer_count} customers")
logger.error(f"Webhook processing failed: {error}")
```

### Health Check Endpoint

```python
# Add to your FastAPI app
@app.get("/health")
async def health_check():
    try:
        # Test database connection
        await db.fetch_one("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}, 500
```

## VII. MVP Launch Checklist

### Technical Requirements
- [ ] Shopify app created and configured
- [ ] Database schema deployed
- [ ] Authentication flow tested
- [ ] Data sync working
- [ ] Webhooks processing correctly
- [ ] Campaign creation functional
- [ ] Email sending working
- [ ] Basic analytics dashboard

### Business Requirements
- [ ] Terms of Service written
- [ ] Privacy Policy created
- [ ] Pricing page ready
- [ ] Support email configured
- [ ] Analytics tracking implemented
- [ ] Error monitoring setup (Sentry/LogRocket)

### Marketing Requirements
- [ ] Landing page created
- [ ] Demo video recorded
- [ ] Testimonials collected
- [ ] Social media accounts setup
- [ ] Launch announcement prepared

## VIII. Post-Launch Monitoring

### Key Metrics to Track
```sql
-- Daily active accounts
SELECT COUNT(DISTINCT account_id) 
FROM accounts 
WHERE last_login > NOW() - INTERVAL '1 day';

-- Campaign performance
SELECT 
    DATE(created_at) as date,
    COUNT(*) as campaigns_created,
    SUM(sent_count) as emails_sent
FROM campaigns 
WHERE created_at > NOW() - INTERVAL '7 days'
GROUP BY DATE(created_at);

-- Data sync health
SELECT 
    account_id,
    COUNT(*) as customers_synced,
    MAX(updated_at) as last_sync
FROM customers 
WHERE created_at > NOW() - INTERVAL '1 day'
GROUP BY account_id;
```

### Error Monitoring Setup
```python
# Add Sentry for error tracking
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration

sentry_sdk.init(
    dsn="your_sentry_dsn",
    integrations=[FastApiIntegration()],
    traces_sample_rate=1.0
)
```

## IX. Scaling Considerations

### When to Scale Up
- **Database:** 100+ active accounts
- **Background Jobs:** 1000+ daily operations  
- **API Requests:** 1000+ concurrent users
- **Storage:** 1GB+ data per account

### Upgrade Path
1. **Phase 1:** Optimize queries and add caching
2. **Phase 2:** Add read replicas
3. **Phase 3:** Microservice architecture
4. **Phase 4:** Multi-region deployment

This MVP setup should get you to market quickly with a solid foundation for growth.