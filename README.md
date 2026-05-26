# AI Revenue Agent for E-commerce (PRD-Aligned MVP)

An autonomous AI agent that automatically converts Shopify store visitors into buyers and repeat customers.

## PRD Alignment

✅ **Target:** Small Shopify stores ($10k-$500k/month)
✅ **Value:** Autonomous revenue recovery without manual effort
✅ **Scope:** Email channel only (V1)
✅ **Pricing:** $29/month + 3% recovered revenue
✅ **Onboarding:** <10 minutes installation

## Current Status

✅ **Core Architecture:** PRD-aligned AI agent structure
✅ **Database Schema:** Full PRD-compliant multi-tenant design
✅ **Documentation:** PRD implementation plan complete
✅ **AI Agent Core:** Context/decision engine foundation
✅ **Shopify Integration:** Event processing ready

🏗️ **In Progress:**
- AI decision engine implementation
- Shopify app UI (understanding-not-managing)
- Revenue attribution system
- Autonomous messaging flows

## Architecture

AI Revenue Agent as a Shopify app with embedded admin interface for understanding-not-managing:

```
yona-marketing/
├── backend/                 # Python FastAPI backend (AI agent core)
│   ├── app/                 # Main application
│   │   ├── api/             # API endpoints (Shopify webhooks, AI decisions)
│   │   ├── core/            # Core configuration
│   │   ├── models/          # Data models (PRD-compliant schema)
│   │   ├── services/        # Business logic (autonomous revenue engine)
│   │   └── main.py          # Application entry point
│   ├── requirements.txt     # Python dependencies
│   └── README.md            # Backend documentation

├── docs/                    # Documentation
│   ├── README.md           # Documentation structure guide
│   ├── startup_mvp_architecture.md # PRD-aligned architecture
│   ├── prd_implementation_plan.md # V1 implementation roadmap
│   ├── project_status.md   # Current development status
│   ├── mvp_deployment_guide.md # Deployment instructions
│   ├── mvp_authentication_implementation.md # Shopify auth
│   ├── shopify_integration.md # Shopify API integration
│   ├── shopify_app_development.md # Shopify app setup
│   ├── architecture.md     # High-level overview
│   ├── deployment.md       # Production deployment
│   └── supabase_setup.md   # Database setup
└── README.md               # This file
```

## Getting Started

### Prerequisites

- Python 3.9+

- PostgreSQL (for development)
- Supabase account (for production)

### Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```

2. Create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Configure environment variables (see [backend/README.md](backend/README.md))

5. Run the application:
   ```bash
   uvicorn app.main:app --reload
   ```



## Database Setup

### Development (Local PostgreSQL)
```bash
createdb yona_marketing
psql -d yona_marketing -f prd_database_schema.sql
```

### Production (Supabase)
1. Create Supabase account at [https://supabase.com](https://supabase.com)
2. Create new project
3. Run `prd_database_schema.sql` in SQL editor
4. Configure environment variables:
   ```bash
   DATABASE_URL=postgresql://...
   ```

See [docs/supabase_setup.md](docs/supabase_setup.md) for details.

## Deployment

The application is designed for deployment on Render with Supabase for database.

For detailed deployment instructions, see [docs/deployment.md](docs/deployment.md).