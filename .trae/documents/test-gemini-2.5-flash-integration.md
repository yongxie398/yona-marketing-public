# Plan: Test Gemini 2.5 Flash LLM Provider Integration

## Overview

The Gemini 2.5 Flash integration is already implemented in the codebase. This plan covers creating comprehensive tests to verify all Gemini-related changes work correctly, including a live API test using the provided API key.

## What's Already Implemented

- `config.py`: `GEMINI_API_KEY`, `GEMINI_MODEL` settings + `gemini_api_key_validator`
- `ai_service.py`: Gemini client init, `_generate_with_gemini()`, routing in both prod and dev tiers
- `system.py`: `gemini_model` in `/api/v1/system/config` endpoint
- `requirements.txt`: `google-generativeai==0.8.5`

## Test Plan

### Test File 1: `tests/unit/test_gemini_provider.py` — Unit Tests (Mocked)

These tests mock the Gemini SDK and verify the internal logic without making real API calls.

**Test Group 1: Config Validation**
1. `test_gemini_model_default` — Verify `GEMINI_MODEL` defaults to `"gemini-2.5-flash"`
2. `test_gemini_api_key_validator_warns_when_prod_provider_gemini_no_key` — When `PROD_LLM_PROVIDER=gemini` and no key in dev environment, should print warning (not raise)
3. `test_gemini_api_key_validator_raises_when_prod_provider_gemini_no_key_in_production` — When `PROD_LLM_PROVIDER=gemini` and no key in production, should raise `ValueError`
4. `test_gemini_api_key_validator_warns_when_dev_provider_gemini_no_key` — When `DEV_LLM_PROVIDER=gemini` and no key, should print warning
5. `test_gemini_api_key_validator_passes_with_key` — When key is set, no warning/error

**Test Group 2: AIService Gemini Client Initialization**
6. `test_gemini_client_initialized_with_api_key` — When `GEMINI_API_KEY` is set and `genai` is importable, `self.gemini_client` should be set
7. `test_gemini_client_not_initialized_without_api_key` — When `GEMINI_API_KEY` is empty, `self.gemini_client` should be `None`
8. `test_gemini_client_not_initialized_when_genai_not_importable` — When `genai` is `None` (import failed), `self.gemini_client` should be `None`
9. `test_gemini_client_init_failure_handled_gracefully` — When `genai.configure()` raises, `self.gemini_client` should be `None` (no crash)

**Test Group 3: `_generate_with_gemini()` Method**
10. `test_generate_with_gemini_success` — Mock Gemini response with text and usage_metadata; verify correct return dict with `content`, `token_usage`, `model_used`
11. `test_generate_with_gemini_empty_text_response` — When `response.text` is empty/None, content should be `""`
12. `test_generate_with_gemini_no_usage_metadata` — When response has no `usage_metadata`, `token_usage` should be `0`
13. `test_generate_with_gemini_exception_prod_tier_falls_back_to_dev` — On exception with `llm_tier="prod"`, should call `_generate_with_dev_llm()`
14. `test_generate_with_gemini_exception_dev_tier_returns_fallback` — On exception with `llm_tier="dev"`, should return `{"content": "", "token_usage": 0, "model_used": "fallback/failed"}`
15. `test_generate_with_gemini_no_client_prod_tier_falls_back_to_dev` — When `self.gemini_client` is `None` and `llm_tier="prod"`, should call `_generate_with_dev_llm()`
16. `test_generate_with_gemini_no_client_dev_tier_returns_fallback` — When `self.gemini_client` is `None` and `llm_tier="dev"`, should return `fallback/failed`

**Test Group 4: Routing Logic**
17. `test_prod_tier_routes_to_gemini_when_provider_is_gemini` — When `PROD_LLM_PROVIDER=gemini` and `self.gemini_client` is set, `generate_content()` should call `_generate_with_gemini()`
18. `test_prod_tier_falls_back_to_dev_when_gemini_not_available` — When `PROD_LLM_PROVIDER=gemini` but `self.gemini_client` is `None`, should fall back to `_generate_with_dev_llm()`
19. `test_dev_tier_routes_to_gemini_when_provider_is_gemini` — When `DEV_LLM_PROVIDER=gemini` and `self.gemini_client` is set, `_generate_with_dev_llm()` should call `_generate_with_gemini()`
20. `test_dev_tier_gemini_failure_falls_back_to_ollama_cloud` — When `DEV_LLM_PROVIDER=gemini` and Gemini fails, should fall through to ollama-cloud

**Test Group 5: System Config Endpoint**
21. `test_system_config_includes_gemini_model` — The `/api/v1/system/config` endpoint should include `gemini_model` in its response

### Test File 2: `tests/manual/test_gemini_live.py` — Live API Test

This test uses the real Gemini API key to make an actual API call and verify end-to-end functionality.

22. `test_gemini_live_generation` — Create an `AIService` with the real API key, call `generate_content()` with a simple prompt, verify non-empty content, positive token usage, and `model_used` starting with `"gemini/"`
23. `test_gemini_live_prod_tier` — Test with `PROD_LLM_PROVIDER=gemini` and `llm_tier="prod"`, verify correct routing and response
24. `test_gemini_live_dev_tier` — Test with `DEV_LLM_PROVIDER=gemini` and `llm_tier="dev"`, verify correct routing and response

## Implementation Steps

1. Create `tests/unit/test_gemini_provider.py` with all unit tests (Test Groups 1-5)
2. Create `tests/manual/test_gemini_live.py` with live API tests
3. Set `GEMINI_API_KEY=AIzaSyBKw1kJHOnbWf33SwN7wJpgaGojEm_hHm8` in `.env` file
4. Run unit tests to verify all pass
5. Run live test to verify real API connectivity

## Key Testing Patterns (from existing codebase)

- Use `unittest.mock.AsyncMock`/`MagicMock` for mocking
- Use `@pytest.mark.asyncio` for async test functions
- Use `patch` context managers for mocking settings and imports
- For config tests, instantiate `Settings()` directly with override values
- For AIService tests, manually set `self.gemini_client`, `self.openai_client`, etc. after construction
- Sentinel value pattern: `model_used="fallback/failed"` signals AI failure
