# Yona Marketing Backend

This is the backend API for Yona Marketing, an AI Sales & Marketing Agent for Small Businesses.

## Getting Started

### Prerequisites

- Python 3.9+
- PostgreSQL (for development)
- Supabase account (for production)

### Installation

1. Create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### Configuration

Create a `.env` file in this directory with your configuration:

```bash
# Database configuration (development)
DATABASE_URL=postgresql://user:password@localhost:5432/yona_marketing

# Supabase configuration (production)
SUPABASE_URL=https://your-project-ref.supabase.co
# SUPABASE_KEY accepts both legacy JWT service_role keys and new sb_secret_... service role keys
SUPABASE_KEY=your-service-role-key
USE_SUPABASE=false  # Set to true for production

# Supabase Connection Pooling
# For serverless functions, use transaction mode (port 6543)
# SUPABASE_URL=postgres://postgres.[PROJECT_REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres
# For persistent connections, use session mode (port 5432)
# SUPABASE_URL=postgres://postgres.[PROJECT_REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:5432/postgres

# AI Providers
OPENAI_API_KEY=your-openai-key  # Optional for development
DEV_LLM_PROVIDER=ollama
DEV_LLM_MODEL=llama3

# Ollama Cloud Configuration (uncomment and fill in if using Ollama Cloud)
# DEV_LLM_PROVIDER=ollama-cloud
# DEV_LLM_MODEL=gpt-oss:20b-cloud
# OLLAMA_CLOUD_API_KEY=your_ollama_cloud_api_key_here
# OLLAMA_CLOUD_BASE_URL=https://api.ollama.cloud/v1

# Security
SECRET_KEY=your-secret-key
```

### Running the Application

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.

### Testing Supabase Configuration

Run the Supabase connection test script:

```bash
python test_supabase.py
```

### Testing Ollama Cloud Configuration

If you're using Ollama Cloud, run the Ollama Cloud test script:

```bash
python test_ollama_cloud.py
```

## Connection Pooling

The application supports Supabase's built-in connection pooling through Supavisor:

1. **Transaction Mode** (port 6543) - Recommended for serverless functions
2. **Session Mode** (port 5432) - Recommended for persistent connections

See [Supabase Setup Guide](../docs/supabase_setup.md) for detailed configuration instructions.