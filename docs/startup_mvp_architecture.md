# PRD-Aligned AI Revenue Agent Architecture

## I. Architecture Vision (PRD-Compliant)

### Product Positioning
**AI Revenue Agent for E-commerce**

**Target:** Small Shopify stores ($10k-$500k/month revenue)
**Value Proposition:** Automatically convert visitors to buyers and repeat customers

### Core Principles (From PRD)
1. **Autonomous AI Agent** - Acts, doesn't assist
2. **Revenue-Focused** - Monetizes on value delivered
3. **Fast Time-to-Value** - <10 minute onboarding
4. **Single Store Focus** - One store = one account
5. **Email Channel Only** (V1 scope)

### Pragmatic Foundational Principles

1. **Simple Multi-Tenancy**
   - One user = one tenant initially (simpler UX)
   - Expand to multi-tenant later when needed
   - Focus on core value first

2. **Shopify-First Approach**
   - Shopify IS the core initially (no abstraction overhead)
   - Add channel abstraction when we have 50+ active merchants
   - Ship working product > perfect architecture

3. **Growth-Oriented Data Model**
   - Start simple, evolve gradually
   - Denormalize where it saves engineering time
   - Add indexes and optimizations based on real usage

## II. Simplified Architecture (Startup Edition)

```
┌─────────────────────────────────────────────┐
│           Client Applications               │
│  Shopify App | Web Dashboard | Mobile Web   │
└─────────────────────┬───────────────────────┘
                      │
┌─────────────────────▼───────────────────────┐
│           API Gateway (FastAPI)             │
│  Auth | Rate Limiting | Request Routing     │
└─────────────────────┬───────────────────────┘
                      │
┌─────────────────────▼───────────────────────┐
│           Core Application Layer            │
│                                             │
│  User Management    │  Store Integration    │
│  Template Engine    │  Campaign Scheduler   │
│  Analytics          │  AI Services          │
└─────────────────────┬───────────────────────┘
                      │
┌─────────────────────▼───────────────────────┐
│           Data & Integration Layer          │
│                                             │
│  PostgreSQL DB      │  Shopify Webhooks     │
│  Redis Cache        │  Background Workers   │
└─────────────────────────────────────────────┘
```

## III. Minimal Viable Data Model

### 1. Simplified Identity Model

```sql
-- Single table for MVP simplicity
accounts (
  id SERIAL PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,  -- Shopify email
  shop_domain VARCHAR(255) UNIQUE,     -- Shopify myshopify.com domain
  access_token TEXT,                   -- Shopify token
  plan VARCHAR(50) DEFAULT 'free',
  status VARCHAR(20) DEFAULT 'active',
  created_at TIMESTAMP DEFAULT NOW(),
  last_login TIMESTAMP
);

-- Simple role system for now
account_roles (
  account_id INTEGER REFERENCES accounts(id),
  role VARCHAR(20) DEFAULT 'owner',  -- owner/marketer/analyst
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 2. Business Data Model

```sql
-- Customers (denormalized for performance)
customers (
  id SERIAL PRIMARY KEY,
  account_id INTEGER REFERENCES accounts(id),
  shopify_customer_id VARCHAR(255),
  email VARCHAR(255),
  first_name VARCHAR(100),
  last_name VARCHAR(100),
  tags TEXT,
  total_spent DECIMAL(10,2) DEFAULT 0,
  orders_count INTEGER DEFAULT 0,
  last_order_date TIMESTAMP,
  created_at TIMESTAMP DEFAULT NOW()
);

-- Orders (minimal fields for MVP)
orders (
  id SERIAL PRIMARY KEY,
  account_id INTEGER REFERENCES accounts(id),
  shopify_order_id VARCHAR(255),
  customer_id INTEGER REFERENCES customers(id),
  order_number VARCHAR(50),
  total_price DECIMAL(10,2),
  financial_status VARCHAR(20),
  created_at TIMESTAMP
);

-- Products (basic info)
products (
  id SERIAL PRIMARY KEY,
  account_id INTEGER REFERENCES accounts(id),
  shopify_product_id VARCHAR(255),
  title VARCHAR(500),
  product_type VARCHAR(255),
  price DECIMAL(10,2),
  status VARCHAR(20) DEFAULT 'active',
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 3. Marketing Core

```sql
-- Templates (merged messaging + prompt templates for simplicity)
templates (
  id SERIAL PRIMARY KEY,
  account_id INTEGER REFERENCES accounts(id),
  name VARCHAR(255),
  type VARCHAR(20), -- 'email', 'sms', 'prompt'
  subject TEXT,     -- For emails
  content TEXT,     -- Body content or prompt
  variables JSONB,  -- Required variables
  created_at TIMESTAMP DEFAULT NOW()
);

-- Campaigns
campaigns (
  id SERIAL PRIMARY KEY,
  account_id INTEGER REFERENCES accounts(id),
  name VARCHAR(255),
  template_id INTEGER REFERENCES templates(id),
  status VARCHAR(20) DEFAULT 'draft', -- draft/sending/completed
  scheduled_at TIMESTAMP,
  sent_count INTEGER DEFAULT 0,
  created_at TIMESTAMP DEFAULT NOW()
);

-- Campaign recipients (simple join table)
campaign_recipients (
  campaign_id INTEGER REFERENCES campaigns(id),
  customer_id INTEGER REFERENCES customers(id),
  status VARCHAR(20) DEFAULT 'pending', -- pending/sent/failed
  sent_at TIMESTAMP
);
```

## IV. MVP Implementation Flow

### 1. Authentication Flow (Simplified)

```python
# backend/app/api/auth.py
@router.get("/install")
async def shopify_install(shop: str, code: str):
    """MVP installation - simple account creation"""
    # Get access token from Shopify
    access_token = exchange_code_for_token(shop, code)
    
    # Get shop info
    shop_info = get_shopify_shop_info(shop, access_token)
    
    # Create or update account
    account = await create_or_update_account(
        email=shop_info['email'],
        shop_domain=shop,
        access_token=access_token
    )
    
    # Set session cookie
    response = RedirectResponse("/dashboard")
    response.set_cookie("session_token", create_jwt(account.id))
    return response

async def create_or_update_account(email: str, shop_domain: str, access_token: str):
    """Simple upsert pattern"""
    # Check if account exists
    account = await db.fetch_one(
        "SELECT * FROM accounts WHERE shop_domain = $1", 
        shop_domain
    )
    
    if account:
        # Update existing
        await db.execute(
            "UPDATE accounts SET access_token = $1, last_login = NOW() WHERE id = $2",
            access_token, account['id']
        )
        return account
    else:
        # Create new
        return await db.fetch_one(
            """INSERT INTO accounts (email, shop_domain, access_token, created_at, last_login)
               VALUES ($1, $2, $3, NOW(), NOW()) RETURNING *""",
            email, shop_domain, access_token
        )
```

### 2. Data Sync (Background Worker)

```python
# backend/workers/data_sync.py
import asyncio
from datetime import datetime, timedelta

class DataSyncWorker:
    def __init__(self):
        self.running = False
    
    async def sync_account_data(self, account_id: int):
        """Sync all data for an account"""
        account = await db.fetch_one("SELECT * FROM accounts WHERE id = $1", account_id)
        
        # Sync customers
        await self.sync_customers(account)
        
        # Sync orders (last 30 days for MVP)
        await self.sync_orders(account, days_back=30)
        
        # Sync products
        await self.sync_products(account)
    
    async def sync_customers(self, account):
        """Sync customers from Shopify"""
        shopify_customers = await shopify_api.get_customers(
            account['shop_domain'], 
            account['access_token']
        )
        
        for customer in shopify_customers:
            await db.execute("""
                INSERT INTO customers (
                    account_id, shopify_customer_id, email, first_name, last_name,
                    tags, total_spent, orders_count, last_order_date
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                ON CONFLICT (account_id, shopify_customer_id) 
                DO UPDATE SET
                    email = EXCLUDED.email,
                    first_name = EXCLUDED.first_name,
                    last_order_date = EXCLUDED.last_order_date
            """, 
            account['id'], customer['id'], customer['email'], 
            customer['first_name'], customer['last_name'],
            ','.join(customer.get('tags', [])),
            customer.get('total_spent', 0),
            customer.get('orders_count', 0),
            customer.get('last_order_date')
            )
    
    # Similar methods for orders and products...
```

### 3. Webhook Handler (Real-time Updates)

```python
# backend/app/webhooks/shopify.py
@router.post("/webhooks/orders/create")
async def handle_order_create(request: Request):
    """Handle new orders in real-time"""
    payload = await request.json()
    
    # Extract account from webhook headers or domain
    account = await get_account_from_webhook(request)
    
    # Create/update order
    await db.execute("""
        INSERT INTO orders (
            account_id, shopify_order_id, customer_id, order_number,
            total_price, financial_status, created_at
        ) VALUES ($1, $2, $3, $4, $5, $6, $7)
        ON CONFLICT (account_id, shopify_order_id) DO UPDATE SET
            financial_status = EXCLUDED.financial_status
    """,
    account['id'], payload['id'], payload['customer']['id'],
    payload['order_number'], payload['total_price'],
    payload['financial_status'], payload['created_at']
    )
    
    # Trigger any relevant automations
    await trigger_order_automations(account['id'], payload)
    
    return {"status": "ok"}
```

## V. Resource-Conscious Implementation Choices

### Database Strategy
- **Single PostgreSQL instance** (Heroku/Railway for MVP)
- **Denormalized where it saves queries** (customers table includes calculated fields)
- **Basic indexes** on foreign keys and commonly queried fields
- **No sharding** until 10K+ active accounts

### Caching Approach
```python
# Simple Redis caching for expensive operations
import redis
import json

redis_client = redis.from_url(os.getenv("REDIS_URL"))

def cache_shopify_data(key: str, data: dict, ttl: int = 3600):
    """Cache Shopify API responses"""
    redis_client.setex(f"shopify:{key}", ttl, json.dumps(data))

def get_cached_shopify_data(key: str) -> Optional[dict]:
    """Retrieve cached Shopify data"""
    cached = redis_client.get(f"shopify:{key}")
    return json.loads(cached) if cached else None
```

### Background Jobs (Simple Queue)
```python
# Using simple database-based queue for MVP
async def enqueue_job(job_type: str, account_id: int, data: dict):
    """Simple job queue using database"""
    await db.execute("""
        INSERT INTO jobs (job_type, account_id, data, status, created_at)
        VALUES ($1, $2, $3, 'pending', NOW())
    """, job_type, account_id, json.dumps(data))

# Worker process
async def process_jobs():
    """Simple job processor"""
    while True:
        job = await db.fetch_one("""
            SELECT * FROM jobs 
            WHERE status = 'pending' 
            ORDER BY created_at 
            LIMIT 1 FOR UPDATE SKIP LOCKED
        """)
        
        if job:
            try:
                await db.execute(
                    "UPDATE jobs SET status = 'processing' WHERE id = $1",
                    job['id']
                )
                
                # Process based on job type
                if job['job_type'] == 'sync_data':
                    await sync_account_data(job['account_id'])
                
                await db.execute(
                    "UPDATE jobs SET status = 'completed' WHERE id = $1",
                    job['id']
                )
            except Exception as e:
                await db.execute(
                    "UPDATE jobs SET status = 'failed', error = $1 WHERE id = $2",
                    str(e), job['id']
                )
        
        await asyncio.sleep(5)  # Poll every 5 seconds
```

## VI. MVP Feature Set Priority

### Phase 1: Core Foundation (Weeks 1-3)
- [ ] Shopify app installation
- [ ] Basic authentication
- [ ] Customer data sync
- [ ] Simple email templates

### Phase 2: Campaign Basics (Weeks 4-6)
- [ ] Manual campaign creation
- [ ] Customer segmentation (tags, spending)
- [ ] Email sending
- [ ] Basic analytics

### Phase 3: Automation (Weeks 7-9)
- [ ] Webhook-triggered campaigns
- [ ] Abandoned cart recovery
- [ ] Welcome series
- [ ] Basic A/B testing

### Phase 4: AI Enhancement (Weeks 10-12)
- [ ] AI subject line generation
- [ ] Smart send time optimization
- [ ] Customer clustering
- [ ] Basic recommendations

## VII. Cost-Effective Infrastructure

### Hosting Options (MVP Budget: ~$100/month)
- **Railway/Heroku:** $20-50/month (PostgreSQL + App)
- **Redis:** $10-20/month (Caching)
- **Cloudflare Workers:** $5-10/month (Edge functions)
- **Simple Analytics:** Built-in or Plausible ($10/month)

### Monitoring & Logging
```python
# Simple logging for MVP
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

def log_user_action(account_id: int, action: str, details: dict = None):
    """Simple action logging"""
    logger.info(f"Account {account_id}: {action} - {details or ''}")

# Basic metrics collection
async def record_metric(metric_name: str, account_id: int, value: float = 1):
    """Simple metric recording"""
    await db.execute("""
        INSERT INTO metrics (metric_name, account_id, value, recorded_at)
        VALUES ($1, $2, $3, NOW())
    """, metric_name, account_id, value)
```

## VIII. Growth Path

### When to Add Complexity
- **Multi-tenant model:** 50+ active accounts
- **Channel abstraction:** 20+ accounts requesting non-Shopify integrations
- **Advanced analytics:** $10K+ ARR
- **Microservices:** 1000+ active accounts

### Technical Debt Management
- Document shortcuts taken
- Plan refactor milestones
- Keep core business logic clean
- Make data migration paths clear

This lean approach gets a working product to market quickly while maintaining the flexibility to scale when proven valuable.