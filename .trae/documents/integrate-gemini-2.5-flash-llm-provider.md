# Plan: Integrate Gemini 2.5 Flash as LLM Provider

## Overview

Add Google Gemini 2.5 Flash as a new LLM provider in the existing tiered provider architecture. This follows the same patterns established by OpenAI (prod tier) and Ollama (dev tier) implementations.

## Current Architecture

The LLM provider system in [ai_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/ai_service.py) uses a **tiered provider pattern**:

- **Prod tier**: Currently only supports `openai` → falls back to dev LLM
- **Dev tier**: Supports `ollama-cloud` → `ollama` (local) → `fallback/failed`

Each provider has:
1. Client initialization in `__init__`
2. A `_generate_with_<provider>()` method returning `{"content", "token_usage", "model_used"}`
3. Routing logic in `generate_content()` based on tier and provider settings
4. Configuration in [config.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/core/config.py)

## Implementation Steps

### Step 1: Add `google-generativeai` dependency to `requirements.txt`

Add the official Google Generative AI Python SDK:

```
google-generativeai==0.8.5
```

File: [requirements.txt](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/requirements.txt)

### Step 2: Add Gemini configuration settings to `config.py`

Add the following settings to the `Settings` class in the "Multi-LLM Configuration" section:

```python
GEMINI_API_KEY: str = ""
GEMINI_MODEL: str = "gemini-2.5-flash"
```

Also add a field validator for `GEMINI_API_KEY` that warns if missing when Gemini is selected as a provider:

```python
@field_validator('GEMINI_API_KEY')
@classmethod
def gemini_api_key_validator(cls, v: str, info: ValidationInfo) -> str:
    if info.data.get('PROD_LLM_PROVIDER') == 'gemini' and not v:
        if info.data.get('ENVIRONMENT') == 'production':
            raise ValueError('GEMINI_API_KEY must be set when PROD_LLM_PROVIDER is "gemini" in production')
        else:
            print("WARNING: GEMINI_API_KEY is not set. Gemini features will not work.")
    if info.data.get('DEV_LLM_PROVIDER') == 'gemini' and not v:
        if info.data.get('ENVIRONMENT') != 'production':
            print("WARNING: GEMINI_API_KEY is not set. Set GEMINI_API_KEY or change DEV_LLM_PROVIDER to disable this warning.")
    return v
```

File: [config.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/core/config.py)

### Step 3: Add Gemini client initialization and generation method to `ai_service.py`

#### 3a. Add import at top of file

```python
try:
    import google.generativeai as genai
except ImportError:
    genai = None
```

#### 3b. Add client initialization in `__init__`

```python
self.gemini_client = None

if settings.GEMINI_API_KEY and genai:
    try:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        self.gemini_client = genai
        logger.info("Gemini client initialized successfully")
    except Exception as e:
        logger.error("Failed to initialize Gemini client: %s", str(e))
        logger.debug("Traceback: %s", traceback.format_exc())
        self.gemini_client = None
```

#### 3c. Add `_generate_with_gemini()` method

Follow the same pattern as `_generate_with_openai()`:

```python
async def _generate_with_gemini(self, request: AIGenerationRequest, tenant_id: int, prompt: str) -> Dict[str, Any]:
    if self.gemini_client:
        try:
            model_name = settings.GEMINI_MODEL
            model = self.gemini_client.GenerativeModel(model_name)

            def _sync_gemini():
                return model.generate_content(
                    prompt,
                    generation_config=self.gemini_client.types.GenerationConfig(
                        max_output_tokens=500,
                        temperature=0.7
                    )
                )

            response = await asyncio.to_thread(_sync_gemini)

            content = ""
            if response.text:
                content = response.text.strip()

            token_usage = 0
            if hasattr(response, 'usage_metadata'):
                token_usage = getattr(response.usage_metadata, 'total_token_count', 0) or 0

            return {
                "content": content,
                "token_usage": token_usage,
                "model_used": f"gemini/{model_name}"
            }
        except Exception as e:
            logger.error(f"Gemini API call failed: {e}")
            if request.llm_tier == "prod":
                return await self._generate_with_dev_llm(request, tenant_id, prompt)
            return {
                "content": "",
                "token_usage": 0,
                "model_used": "fallback/failed"
            }
    else:
        if request.llm_tier == "prod":
            return await self._generate_with_dev_llm(request, tenant_id, prompt)
        return {
            "content": "",
            "token_usage": 0,
            "model_used": "fallback/failed"
        }
```

#### 3d. Update routing logic in `generate_content()`

Update the prod tier routing to include Gemini:

```python
if llm_tier == "prod":
    if settings.PROD_LLM_PROVIDER == "openai" and self.openai_client:
        response = await self._generate_with_openai(request, tenant_id, prompt)
    elif settings.PROD_LLM_PROVIDER == "gemini" and self.gemini_client:
        response = await self._generate_with_gemini(request, tenant_id, prompt)
    else:
        response = await self._generate_with_dev_llm(request, tenant_id, prompt)
```

Update the dev tier routing in `_generate_with_dev_llm()` to include Gemini:

```python
if settings.DEV_LLM_PROVIDER == "gemini" and self.gemini_client:
    try:
        return await self._generate_with_gemini(request, tenant_id, prompt)
    except Exception as e:
        logger.error(f"Gemini API call failed: {e}")
        pass
```

This should be placed before the existing `ollama-cloud` check, as Gemini would be a higher-priority dev provider.

File: [ai_service.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/ai_service.py)

### Step 4: Update `.env.example` with Gemini configuration

Add to the "AI/LLM CONFIGURATION" section:

```env
# Gemini Configuration (Google AI)
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-2.5-flash
```

Also update the comments for `DEV_LLM_PROVIDER` and `PROD_LLM_PROVIDER` to include `gemini` as an option.

File: [.env.example](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/.env.example)

### Step 5: Update system config endpoint

Add Gemini-related config to the `/api/v1/system/config` endpoint:

```python
@router.get("/config")
async def get_config():
    return {
        "project_name": settings.PROJECT_NAME,
        "api_version": settings.API_V1_STR,
        "use_supabase": settings.USE_SUPABASE,
        "default_llm_tier": settings.DEFAULT_LLM_TIER,
        "dev_llm_provider": settings.DEV_LLM_PROVIDER,
        "dev_llm_model": settings.DEV_LLM_MODEL,
        "prod_llm_provider": settings.PROD_LLM_PROVIDER,
        "prod_llm_model": settings.PROD_LLM_MODEL,
        "gemini_model": settings.GEMINI_MODEL
    }
```

File: [system.py](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/api/api_v1/endpoints/system.py)

## Fallback Chain After Integration

```
Prod tier: OpenAI → Gemini → Dev LLM
Dev tier:  Gemini → Ollama Cloud → Ollama Local → fallback/failed
```

## Files to Modify

| File | Changes |
|------|---------|
| `backend/requirements.txt` | Add `google-generativeai` dependency |
| `backend/app/core/config.py` | Add `GEMINI_API_KEY`, `GEMINI_MODEL` settings + validator |
| `backend/app/services/ai_service.py` | Add Gemini import, client init, `_generate_with_gemini()`, routing updates |
| `backend/.env.example` | Add Gemini configuration section |
| `backend/app/api/api_v1/endpoints/system.py` | Add Gemini config to system config endpoint |

## Key Design Decisions

1. **SDK Choice**: Using `google-generativeai` (official Google AI Python SDK) rather than raw HTTP calls, consistent with how OpenAI uses its official SDK.
2. **Async Handling**: Using `asyncio.to_thread()` for Gemini calls since the SDK is synchronous, same pattern used for Ollama local.
3. **Model Default**: `gemini-2.5-flash` as the default model — fast and cost-effective, suitable for both dev and prod tiers.
4. **Fallback Behavior**: Gemini in prod tier falls back to dev LLM on failure (same as OpenAI). Gemini in dev tier falls back to Ollama Cloud → Ollama Local.
5. **Config Validation**: Same validator pattern as OpenAI — raises error in production if key is missing, warns in development.
