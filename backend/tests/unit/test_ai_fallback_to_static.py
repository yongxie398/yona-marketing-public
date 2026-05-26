"""
Unit Tests: AI Generation Fallback to Static Copy

Tests that when AI generation fails (OpenAI 404, Ollama down, etc.),
the system falls back to campaign-specific static copy instead of
showing broken placeholder text like "AI-generated content for template None".

Covers:
- ai_service.py: fallback/failed sentinel values
- ai_generator.py: detection of failed AI content -> redirect to _generate_static_content()
- config.py: PROD_LLM_MODEL default is gpt-4o

Run: python -m pytest tests/unit/test_ai_fallback_to_static.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4


DEFAULT_VARIABLES = {
    "customer_name": "Test Customer",
    "product_name": "Test Product",
    "store_name": "Test Store",
    "brand_tone": "minimal",
    "checkout_url": "https://test-store.myshopify.com/checkout",
    "product_images": "[]",
    "cart_value": "$100.00",
    "support_email": "support@test.com",
    "unsubscribe_url": "https://test.com/unsubscribe",
    "help_url": "https://test.com/help",
    "store_name_upper": "TEST STORE",
}

DEFAULT_STORE = {
    "id": str(uuid4()),
    "tenant_id": str(uuid4()),
    "domain": "test.myshopify.com",
    "name": "Test Store",
}

MOCK_TEMPLATE = {
    "id": "test-template-id",
    "subject_tpl": "Your cart is waiting",
    "body_tpl": "<html><body>{ai_generated_body}</body></html>",
}


@pytest.fixture
def mock_platform_safety():
    with patch("app.services.platform_safety_service.PlatformSafetyService.is_system_paused", new_callable=AsyncMock, return_value=False):
        yield


@pytest.fixture
def mock_cost_control():
    with patch("app.services.cost_control_service.CostControlService.check_ai_message_cap", new_callable=AsyncMock, return_value={"can_send": True}):
        with patch("app.services.cost_control_service.CostControlService.record_ai_message", new_callable=AsyncMock):
            yield


@pytest.fixture
def mock_content_template():
    with patch(
        "app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template",
        new_callable=AsyncMock,
    ) as mock:
        mock.return_value = MOCK_TEMPLATE.copy()
        yield mock


@pytest.fixture
def mock_fill_template():
    with patch(
        "app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template",
        side_effect=lambda tpl, vars: tpl,
    ) as mock:
        yield mock


@pytest.fixture
def mock_generate_product_images():
    with patch(
        "app.services.enhanced_ai_agent.enhanced_ai_agent_service._generate_product_images_section",
        return_value="",
    ) as mock:
        yield mock


# =============================================================================
# Test Group 1: AIContentGenerator - Fallback to Static on AI Failure
# =============================================================================


@pytest.mark.asyncio
async def test_ai_failure_empty_content_falls_back_to_static(
    mock_platform_safety, mock_cost_control, mock_content_template, mock_fill_template, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator
    from app.models.ai import AIGenerationResponse

    mock_ai = MagicMock()
    mock_ai.generate_content = AsyncMock(
        return_value=AIGenerationResponse(
            content="",
            token_usage=0,
            model_used="fallback/failed",
            processing_time=0.1,
            prompt="test prompt",
        )
    )

    generator = AIContentGenerator(ai_client=mock_ai)

    with patch.object(generator, "_generate_static_content", new_callable=AsyncMock) as mock_static:
        mock_static.return_value = {
            "success": True,
            "email": {"subject": "Your cart is waiting", "body": "static content"},
            "template_id": "test-id",
            "is_static": True,
            "model": "static/template",
            "prompt": "",
            "latency_ms": 0,
        }

        result = await generator.generate(
            campaign_type="cart_abandonment",
            variables=DEFAULT_VARIABLES.copy(),
            store=DEFAULT_STORE.copy(),
        )

        mock_static.assert_called_once_with("cart_abandonment", DEFAULT_VARIABLES.copy())
        assert result["success"] is True
        assert result["model"] == "static/template"


@pytest.mark.asyncio
async def test_ai_failure_fallback_failed_model_falls_back_to_static(
    mock_platform_safety, mock_cost_control, mock_content_template, mock_fill_template, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator
    from app.models.ai import AIGenerationResponse

    mock_ai = MagicMock()
    mock_ai.generate_content = AsyncMock(
        return_value=AIGenerationResponse(
            content="some non-empty content",
            token_usage=0,
            model_used="fallback/failed",
            processing_time=0.1,
            prompt="test prompt",
        )
    )

    generator = AIContentGenerator(ai_client=mock_ai)

    with patch.object(generator, "_generate_static_content", new_callable=AsyncMock) as mock_static:
        mock_static.return_value = {
            "success": True,
            "email": {"subject": "Your cart is waiting", "body": "static content"},
            "template_id": "test-id",
            "is_static": True,
            "model": "static/template",
            "prompt": "",
            "latency_ms": 0,
        }

        result = await generator.generate(
            campaign_type="cart_abandonment",
            variables=DEFAULT_VARIABLES.copy(),
            store=DEFAULT_STORE.copy(),
        )

        mock_static.assert_called_once()


@pytest.mark.asyncio
async def test_ai_failure_whitespace_content_falls_back_to_static(
    mock_platform_safety, mock_cost_control, mock_content_template, mock_fill_template, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator
    from app.models.ai import AIGenerationResponse

    mock_ai = MagicMock()
    mock_ai.generate_content = AsyncMock(
        return_value=AIGenerationResponse(
            content="   \n\t  ",
            token_usage=0,
            model_used="ollama-cloud/llama3",
            processing_time=0.1,
            prompt="test prompt",
        )
    )

    generator = AIContentGenerator(ai_client=mock_ai)

    with patch.object(generator, "_generate_static_content", new_callable=AsyncMock) as mock_static:
        mock_static.return_value = {
            "success": True,
            "email": {"subject": "test", "body": "static content"},
            "template_id": "test-id",
            "is_static": True,
            "model": "static/template",
            "prompt": "",
            "latency_ms": 0,
        }

        result = await generator.generate(
            campaign_type="cart_abandonment",
            variables=DEFAULT_VARIABLES.copy(),
            store=DEFAULT_STORE.copy(),
        )

        mock_static.assert_called_once()


@pytest.mark.asyncio
async def test_ai_failure_returns_static_copy_not_placeholder(
    mock_platform_safety, mock_cost_control, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator

    generator = AIContentGenerator(ai_client=None)

    with patch(
        "app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template",
        new_callable=AsyncMock,
    ) as mock_template:
        mock_template.return_value = {
            "id": "test-id",
            "subject_tpl": "Your cart is waiting",
            "body_tpl": "<html><body>{ai_generated_body}</body></html>",
        }

        with patch(
            "app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template",
            side_effect=lambda tpl, vars: tpl.replace("{ai_generated_body}", vars.get("ai_generated_body", "")),
        ):
            result = await generator.generate(
                campaign_type="cart_abandonment",
                variables=DEFAULT_VARIABLES.copy(),
                store=DEFAULT_STORE.copy(),
            )

            assert result["success"] is True
            body = result["email"]["body"]
            assert "AI-generated content for template" not in body
            assert "AI-generated content for" not in body


@pytest.mark.asyncio
async def test_static_fallback_for_each_campaign_type(
    mock_platform_safety, mock_cost_control, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator

    static_content_map = {
        "cart_abandonment": "You left items in your cart",
        "browse_abandonment": "You recently viewed this item",
        "checkout_abandonment": "Your checkout was not completed",
        "post_purchase": "Your order is being prepared",
        "re_engagement": "New arrivals are available",
    }

    for campaign_type, expected_text in static_content_map.items():
        generator = AIContentGenerator(ai_client=None)

        with patch(
            "app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template",
            new_callable=AsyncMock,
        ) as mock_template:
            mock_template.return_value = {
                "id": "test-id",
                "subject_tpl": "Test Subject",
                "body_tpl": "{ai_generated_body}",
            }

            with patch(
                "app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template",
                side_effect=lambda tpl, vars: tpl.replace("{ai_generated_body}", vars.get("ai_generated_body", "")),
            ):
                result = await generator.generate(
                    campaign_type=campaign_type,
                    variables=DEFAULT_VARIABLES.copy(),
                    store={"id": str(uuid4())},
                )

                assert result["success"] is True, f"Failed for {campaign_type}"
                assert "email" in result, f"No email for {campaign_type}"


@pytest.mark.asyncio
async def test_ai_success_does_not_trigger_static_fallback(
    mock_platform_safety, mock_cost_control, mock_content_template, mock_fill_template, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator
    from app.models.ai import AIGenerationResponse

    mock_ai = MagicMock()
    mock_ai.generate_content = AsyncMock(
        return_value=AIGenerationResponse(
            content="Hey Steven! We noticed you left some items behind. Don't miss out - complete your purchase today!",
            token_usage=50,
            model_used="openai/gpt-4o",
            processing_time=1.5,
            prompt="Generate cart abandonment email",
        )
    )

    generator = AIContentGenerator(ai_client=mock_ai)

    with patch.object(generator, "_generate_static_content", new_callable=AsyncMock) as mock_static:
        mock_static.return_value = {
            "success": True,
            "email": {"subject": "test", "body": "static"},
            "model": "static/template",
        }

        result = await generator.generate(
            campaign_type="cart_abandonment",
            variables=DEFAULT_VARIABLES.copy(),
            store=DEFAULT_STORE.copy(),
        )

        mock_static.assert_not_called()
        assert result["success"] is True
        assert result["model"] != "static/template"


@pytest.mark.asyncio
async def test_no_ai_client_falls_back_to_template(
    mock_platform_safety, mock_cost_control, mock_generate_product_images
):
    from app.services.message_builders.ai_generator import AIContentGenerator

    generator = AIContentGenerator(ai_client=None)

    with patch(
        "app.services.enhanced_ai_agent.enhanced_ai_agent_service._get_content_template",
        new_callable=AsyncMock,
    ) as mock_template:
        mock_template.return_value = {
            "id": "test-id",
            "subject_tpl": "Your cart is waiting",
            "body_tpl": "<html>{ai_generated_body}</html>",
        }

        with patch(
            "app.services.enhanced_ai_agent.enhanced_ai_agent_service._fill_template",
            side_effect=lambda tpl, vars: tpl.replace("{ai_generated_body}", vars.get("ai_generated_body", "MISSING")),
        ):
            result = await generator.generate(
                campaign_type="cart_abandonment",
                variables=DEFAULT_VARIABLES.copy(),
                store={"id": str(uuid4())},
            )

            assert result["success"] is True
            assert result["model"] == "fallback/template"


# =============================================================================
# Test Group 2: AIService - Fallback Sentinel Values
# =============================================================================


@pytest.mark.asyncio
async def test_dev_llm_failure_returns_empty_content():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.ollama_client = None
    service.ollama_cloud_client = None

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    result = await service._generate_with_dev_llm(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == "", f"Expected empty content, got: '{result['content']}'"


@pytest.mark.asyncio
async def test_dev_llm_failure_returns_fallback_failed_model():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.ollama_client = None
    service.ollama_cloud_client = None

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    result = await service._generate_with_dev_llm(request, tenant_id=1, prompt="test prompt")

    assert result["model_used"] == "fallback/failed", f"Expected 'fallback/failed', got: '{result['model_used']}'"


@pytest.mark.asyncio
async def test_ollama_exception_returns_empty_content():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.ollama_cloud_client = None

    mock_ollama = MagicMock()
    mock_ollama.generate.side_effect = Exception("Ollama connection refused")
    service.ollama_client = mock_ollama

    request = AIGenerationRequest(
        campaign_type="cart_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    result = await service._generate_with_dev_llm(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == "", f"Expected empty content on Ollama exception, got: '{result['content']}'"
    assert result["model_used"] == "fallback/failed"


@pytest.mark.asyncio
async def test_no_ollama_client_returns_empty_content():
    from app.services.ai_service import AIService
    from app.models.ai import AIGenerationRequest

    service = AIService()
    service.ollama_client = None
    service.ollama_cloud_client = None

    request = AIGenerationRequest(
        campaign_type="browse_abandonment",
        variables={"customer_name": "Test"},
        llm_tier="dev",
    )

    result = await service._generate_with_dev_llm(request, tenant_id=1, prompt="test prompt")

    assert result["content"] == ""
    assert result["model_used"] == "fallback/failed"
    assert result["token_usage"] == 0


# =============================================================================
# Test Group 3: Config - PROD_LLM_MODEL Default
# =============================================================================


def test_prod_llm_model_default_is_gpt4o():
    from app.core.config import Settings

    settings = Settings(
        OPENAI_API_KEY="test-key",
        SECRET_KEY="a" * 32,
        DATABASE_URL="postgresql://localhost/test",
    )

    assert settings.PROD_LLM_MODEL == "gpt-4o", f"Expected 'gpt-4o', got '{settings.PROD_LLM_MODEL}'"


def test_prod_llm_model_not_gpt4():
    from app.core.config import Settings

    settings = Settings(
        OPENAI_API_KEY="test-key",
        SECRET_KEY="a" * 32,
        DATABASE_URL="postgresql://localhost/test",
    )

    assert settings.PROD_LLM_MODEL != "gpt-4", "PROD_LLM_MODEL should not be the deprecated 'gpt-4'"
