import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from io import StringIO


@pytest.fixture
def base_settings_kwargs():
    return {
        "OPENAI_API_KEY": "test-openai-key",
        "SECRET_KEY": "a" * 32,
        "DATABASE_URL": "postgresql://localhost/test",
        "AI_SERVICE_API_KEY": "a" * 32,
    }


# =============================================================================
# Test Group 1: Config Validation
# =============================================================================


def test_gemini_model_default(base_settings_kwargs):
    from app.core.config import Settings

    settings = Settings(**base_settings_kwargs)
    assert settings.GEMINI_MODEL == "gemini-2.5-flash-lite"


def test_prod_gemini_model_default(base_settings_kwargs):
    from app.core.config import Settings

    settings = Settings(**base_settings_kwargs)
    assert settings.PROD_GEMINI_MODEL == "gemini-2.5-flash-lite"


def test_prod_llm_provider_default_is_gemini(base_settings_kwargs):
    from app.core.config import Settings

    settings = Settings(**base_settings_kwargs)
    assert settings.PROD_LLM_PROVIDER == "gemini"


def test_gemini_api_key_validator_warns_when_prod_provider_gemini_no_key(base_settings_kwargs, capsys):
    from app.core.config import Settings

    kwargs = {**base_settings_kwargs, "PROD_LLM_PROVIDER": "gemini", "GEMINI_API_KEY": ""}
    settings = Settings(**kwargs)
    captured = capsys.readouterr()
    assert "WARNING" in captured.out
    assert "GEMINI_API_KEY" in captured.out


def test_gemini_api_key_validator_errors_in_production_without_key(base_settings_kwargs):
    from app.core.config import Settings
    from pydantic import ValidationError

    kwargs = {
        **base_settings_kwargs,
        "GEMINI_API_KEY": "",
        "ENVIRONMENT": "production",
        "BASE_URL": "https://api.yonamark.com",
        "FRONTEND_URL": "https://app.yonamark.com",
        "SHOPIFY_APP_SECRET": "test-secret-for-production",
        "SHOPIFY_APP_CLIENT_ID": "test-client-id",
        "DEFAULT_FROM_EMAIL": "noreply@example.com",
        "BILLING_TEST_MODE": False,
    }
    with pytest.raises(ValidationError) as exc_info:
        Settings(**kwargs)
    assert "GEMINI_API_KEY" in str(exc_info.value)


def test_gemini_api_key_validator_warns_when_dev_provider_gemini_no_key(base_settings_kwargs, capsys):
    from app.core.config import Settings

    kwargs = {**base_settings_kwargs, "DEV_LLM_PROVIDER": "gemini", "GEMINI_API_KEY": ""}
    settings = Settings(**kwargs)
    captured = capsys.readouterr()
    assert "WARNING" in captured.out
    assert "GEMINI_API_KEY" in captured.out


def test_gemini_api_key_validator_passes_with_key(base_settings_kwargs, capsys):
    from app.core.config import Settings

    kwargs = {
        **base_settings_kwargs,
        "PROD_LLM_PROVIDER": "gemini",
        "DEV_LLM_PROVIDER": "gemini",
        "GEMINI_API_KEY": "AIzaSyTestKey123",
    }
    settings = Settings(**kwargs)
    captured = capsys.readouterr()
    assert "GEMINI_API_KEY" not in captured.out


def test_openai_api_key_warns_when_gemini_is_primary_in_production(base_settings_kwargs, capsys):
    from app.core.config import Settings

    kwargs = {
        **base_settings_kwargs,
        "PROD_LLM_PROVIDER": "gemini",
        "OPENAI_API_KEY": "",
        "GEMINI_API_KEY": "AIzaSyTestKey123",
        "ENVIRONMENT": "production",
        "BASE_URL": "https://api.yonamark.com",
        "FRONTEND_URL": "https://app.yonamark.com",
        "SHOPIFY_APP_SECRET": "test-secret-for-production",
        "SHOPIFY_APP_CLIENT_ID": "test-client-id",
        "DEFAULT_FROM_EMAIL": "noreply@example.com",
        "BILLING_TEST_MODE": False,
    }
    settings = Settings(**kwargs)
    captured = capsys.readouterr()
    assert "OPENAI_API_KEY" in captured.out


# =============================================================================
# Test Group 2: AIService Gemini Client Initialization
# =============================================================================


def test_gemini_client_initialized_with_api_key():
    from app.services.ai_service import AIService

    mock_genai = MagicMock()
    mock_genai.configure = MagicMock()

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = "AIzaSyTestKey123"
        mock_settings.OPENAI_API_KEY = ""
        mock_settings.OLLAMA_CLOUD_API_KEY = None
        mock_settings.OLLAMA_CLOUD_BASE_URL = "https://ollama.com/api/"

        with patch("app.services.ai_service.genai", mock_genai):
            service = AIService()
            assert service.gemini_client is mock_genai
            mock_genai.configure.assert_called_once_with(api_key="AIzaSyTestKey123")


def test_gemini_client_not_initialized_without_api_key():
    from app.services.ai_service import AIService

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        mock_settings.OPENAI_API_KEY = ""
        mock_settings.OLLAMA_CLOUD_API_KEY = None
        mock_settings.OLLAMA_CLOUD_BASE_URL = "https://ollama.com/api/"

        service = AIService()
        assert service.gemini_client is None


def test_gemini_client_not_initialized_when_genai_not_importable():
    from app.services.ai_service import AIService

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = "AIzaSyTestKey123"
        mock_settings.OPENAI_API_KEY = ""
        mock_settings.OLLAMA_CLOUD_API_KEY = None
        mock_settings.OLLAMA_CLOUD_BASE_URL = "https://ollama.com/api/"

        with patch("app.services.ai_service.genai", None):
            service = AIService()
            assert service.gemini_client is None


def test_gemini_client_init_failure_handled_gracefully():
    from app.services.ai_service import AIService

    mock_genai = MagicMock()
    mock_genai.configure.side_effect = Exception("Invalid API key format")

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = "bad-key"
        mock_settings.OPENAI_API_KEY = ""
        mock_settings.OLLAMA_CLOUD_API_KEY = None
        mock_settings.OLLAMA_CLOUD_BASE_URL = "https://ollama.com/api/"

        with patch("app.services.ai_service.genai", mock_genai):
            service = AIService()
            assert service.gemini_client is None


# =============================================================================
# Test Group 3: _generate_with_gemini() Method
# =============================================================================


@pytest.mark.asyncio
async def test_generate_with_gemini_success():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_response = MagicMock()
    mock_response.text = "Hello! This is a Gemini response."
    mock_usage = MagicMock()
    mock_usage.total_token_count = 42
    mock_response.usage_metadata = mock_usage

    mock_model = MagicMock()
    mock_model.generate_content.return_value = mock_response

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model
    mock_genai.types.GenerationConfig.return_value = MagicMock()

    service = AIService()
    service.gemini_client = mock_genai

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        result = await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == "Hello! This is a Gemini response."
    assert result["token_usage"] == 42
    assert result["model_used"] == "gemini/gemini-2.5-flash-lite"


@pytest.mark.asyncio
async def test_generate_with_gemini_uses_prod_model_in_prod_tier():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_response = MagicMock()
    mock_response.text = "Prod Gemini response"
    mock_response.usage_metadata = MagicMock()
    mock_response.usage_metadata.total_token_count = 50

    mock_model = MagicMock()
    mock_model.generate_content.return_value = mock_response

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model
    mock_genai.types.GenerationConfig.return_value = MagicMock()

    service = AIService()
    service.gemini_client = mock_genai

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="prod",
    )

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-pro"
        result = await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")

    assert result["model_used"] == "gemini/gemini-2.5-pro"
    mock_genai.GenerativeModel.assert_called_with("gemini-2.5-pro")


@pytest.mark.asyncio
async def test_generate_with_gemini_empty_text_response():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_response = MagicMock()
    mock_response.text = ""
    mock_response.usage_metadata = MagicMock()
    mock_response.usage_metadata.total_token_count = 10

    mock_model = MagicMock()
    mock_model.generate_content.return_value = mock_response

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model
    mock_genai.types.GenerationConfig.return_value = MagicMock()

    service = AIService()
    service.gemini_client = mock_genai

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        result = await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == ""


@pytest.mark.asyncio
async def test_generate_with_gemini_no_usage_metadata():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_response = MagicMock()
    mock_response.text = "Some response text"
    del mock_response.usage_metadata

    mock_model = MagicMock()
    mock_model.generate_content.return_value = mock_response

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model
    mock_genai.types.GenerationConfig.return_value = MagicMock()

    service = AIService()
    service.gemini_client = mock_genai

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        result = await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")

    assert result["token_usage"] == 0


@pytest.mark.asyncio
async def test_generate_with_gemini_exception_prod_tier_raises():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_model = MagicMock()
    mock_model.generate_content.side_effect = Exception("API error")

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model
    mock_genai.types.GenerationConfig.return_value = MagicMock()

    service = AIService()
    service.gemini_client = mock_genai

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="prod",
    )

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        with pytest.raises(Exception, match="API error"):
            await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")


@pytest.mark.asyncio
async def test_generate_with_gemini_exception_dev_tier_returns_fallback():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_model = MagicMock()
    mock_model.generate_content.side_effect = Exception("API error")

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model
    mock_genai.types.GenerationConfig.return_value = MagicMock()

    service = AIService()
    service.gemini_client = mock_genai

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        result = await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == ""
    assert result["token_usage"] == 0
    assert result["model_used"] == "fallback/failed"


@pytest.mark.asyncio
async def test_generate_with_gemini_no_client_prod_tier_raises():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.gemini_client = None

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="prod",
    )

    with pytest.raises(Exception, match="Gemini client not initialized"):
        await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")


@pytest.mark.asyncio
async def test_generate_with_gemini_no_client_dev_tier_returns_fallback():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.gemini_client = None

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    result = await service._generate_with_gemini(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == ""
    assert result["token_usage"] == 0
    assert result["model_used"] == "fallback/failed"


# =============================================================================
# Test Group 4: Routing Logic - Prod Tier
# =============================================================================


@pytest.mark.asyncio
async def test_prod_tier_routes_to_gemini_when_provider_is_gemini():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_genai = MagicMock()
    service = AIService()
    service.gemini_client = mock_genai
    service.openai_client = None

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.PROD_LLM_PROVIDER = "gemini"
        mock_settings.DEFAULT_LLM_TIER = "prod"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"

        with patch.object(service, "_generate_with_gemini", new_callable=AsyncMock) as mock_gemini:
            mock_gemini.return_value = {
                "content": "Gemini response",
                "token_usage": 10,
                "model_used": "gemini/gemini-2.5-flash-lite",
            }

            with patch.object(service, "_fill_template_variables", new_callable=AsyncMock) as mock_fill:
                mock_fill.return_value = "test prompt"

                request = AIGenerationRequest(
                    campaign_type="cart_abandonment",
                    variables={"customer_name": "Test"},
                    llm_tier="prod",
                )

                response = await service.generate_content(request, tenant_id=1)

                mock_gemini.assert_called_once()
                assert response.model_used == "gemini/gemini-2.5-flash-lite"


@pytest.mark.asyncio
async def test_prod_tier_gemini_fails_falls_back_to_openai():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.gemini_client = MagicMock()
    service.openai_client = MagicMock()

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.PROD_LLM_PROVIDER = "gemini"
        mock_settings.DEFAULT_LLM_TIER = "prod"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_LLM_MODEL = "gpt-4o"

        with patch.object(service, "_generate_with_gemini", new_callable=AsyncMock) as mock_gemini:
            mock_gemini.side_effect = Exception("Gemini API error")

            with patch.object(service, "_generate_with_openai", new_callable=AsyncMock) as mock_openai:
                mock_openai.return_value = {
                    "content": "OpenAI fallback response",
                    "token_usage": 20,
                    "model_used": "openai/gpt-4o",
                }

                with patch.object(service, "_fill_template_variables", new_callable=AsyncMock) as mock_fill:
                    mock_fill.return_value = "test prompt"

                    request = AIGenerationRequest(
                        campaign_type="cart_abandonment",
                        variables={"customer_name": "Test"},
                        llm_tier="prod",
                    )

                    response = await service.generate_content(request, tenant_id=1)

                    mock_gemini.assert_called_once()
                    mock_openai.assert_called_once()
                    assert response.model_used == "openai/gpt-4o"


@pytest.mark.asyncio
async def test_prod_tier_all_providers_fail_returns_fallback():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.gemini_client = None
    service.openai_client = None

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.PROD_LLM_PROVIDER = "gemini"
        mock_settings.DEFAULT_LLM_TIER = "prod"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"

        with patch.object(service, "_fill_template_variables", new_callable=AsyncMock) as mock_fill:
            mock_fill.return_value = "test prompt"

            request = AIGenerationRequest(
                campaign_type="cart_abandonment",
                variables={"customer_name": "Test"},
                llm_tier="prod",
            )

            response = await service.generate_content(request, tenant_id=1)

            assert response.model_used == "fallback/failed"


@pytest.mark.asyncio
async def test_prod_tier_openai_primary_gemini_fallback():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.gemini_client = MagicMock()
    service.openai_client = MagicMock()

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.PROD_LLM_PROVIDER = "openai"
        mock_settings.DEFAULT_LLM_TIER = "prod"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_LLM_MODEL = "gpt-4o"

        with patch.object(service, "_generate_with_openai", new_callable=AsyncMock) as mock_openai:
            mock_openai.side_effect = Exception("OpenAI API error")

            with patch.object(service, "_generate_with_gemini", new_callable=AsyncMock) as mock_gemini:
                mock_gemini.return_value = {
                    "content": "Gemini fallback response",
                    "token_usage": 15,
                    "model_used": "gemini/gemini-2.5-flash-lite",
                }

                with patch.object(service, "_fill_template_variables", new_callable=AsyncMock) as mock_fill:
                    mock_fill.return_value = "test prompt"

                    request = AIGenerationRequest(
                        campaign_type="cart_abandonment",
                        variables={"customer_name": "Test"},
                        llm_tier="prod",
                    )

                    response = await service.generate_content(request, tenant_id=1)

                    mock_openai.assert_called_once()
                    mock_gemini.assert_called_once()
                    assert response.model_used == "gemini/gemini-2.5-flash-lite"


# =============================================================================
# Test Group 5: Routing Logic - Dev Tier (unchanged)
# =============================================================================


@pytest.mark.asyncio
async def test_dev_tier_routes_to_gemini_when_provider_is_gemini():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    mock_genai = MagicMock()
    service = AIService()
    service.gemini_client = mock_genai
    service.ollama_client = None
    service.ollama_cloud_client = None

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.DEV_LLM_PROVIDER = "gemini"
        mock_settings.DEFAULT_LLM_TIER = "dev"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"

        with patch.object(service, "_generate_with_gemini", new_callable=AsyncMock) as mock_gemini:
            mock_gemini.return_value = {
                "content": "Gemini dev response",
                "token_usage": 5,
                "model_used": "gemini/gemini-2.5-flash-lite",
            }

            with patch.object(service, "_fill_template_variables", new_callable=AsyncMock) as mock_fill:
                mock_fill.return_value = "test prompt"

                request = AIGenerationRequest(
                    campaign_type="cart_abandonment",
                    variables={"customer_name": "Test"},
                    llm_tier="dev",
                )

                response = await service.generate_content(request, tenant_id=1)

                mock_gemini.assert_called_once()
                assert response.model_used == "gemini/gemini-2.5-flash-lite"


@pytest.mark.asyncio
async def test_dev_tier_gemini_failure_falls_back_to_local_ollama():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.gemini_client = MagicMock()
    service.ollama_cloud_client = None

    mock_ollama = MagicMock()
    mock_ollama.generate.return_value = {"response": "Ollama local response", "eval_count": 10}
    service.ollama_client = mock_ollama

    with patch("app.services.ai_service.settings") as mock_settings:
        mock_settings.DEV_LLM_PROVIDER = "gemini"
        mock_settings.DEFAULT_LLM_TIER = "dev"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.PROD_GEMINI_MODEL = "gemini-2.5-flash-lite"
        mock_settings.DEV_LLM_MODEL = "llama3"

        with patch.object(service, "_generate_with_gemini", new_callable=AsyncMock) as mock_gemini:
            mock_gemini.side_effect = Exception("Gemini API error")

            with patch.object(service, "_fill_template_variables", new_callable=AsyncMock) as mock_fill:
                mock_fill.return_value = "test prompt"

                request = AIGenerationRequest(
                    campaign_type="cart_abandonment",
                    variables={"customer_name": "Test"},
                    llm_tier="dev",
                )

                response = await service.generate_content(request, tenant_id=1)

                assert response.content == "Ollama local response"
                assert response.token_usage == 10


# =============================================================================
# Test Group 6: System Config Endpoint
# =============================================================================


@pytest.mark.asyncio
async def test_system_config_includes_gemini_model():
    from app.api.api_v1.endpoints.system import get_config

    response = await get_config()
    assert "gemini_model" in response
    assert response["gemini_model"] == "gemini-2.5-flash-lite"


@pytest.mark.asyncio
async def test_system_config_includes_prod_gemini_model():
    from app.api.api_v1.endpoints.system import get_config

    response = await get_config()
    assert "prod_gemini_model" in response
    assert response["prod_gemini_model"] == "gemini-2.5-flash-lite"
