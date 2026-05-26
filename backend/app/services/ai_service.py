from app.core.config import settings
from app.models.ai import AIGenerationRequest, AIGenerationResponse
from app.services.database_service import DatabaseService
from typing import Dict, Any, Optional
import asyncio
import time
import traceback
import httpx
import logging

logger = logging.getLogger(__name__)

try:
    import ollama
except ImportError:
    ollama = None

try:
    from openai import AsyncOpenAI
except ImportError:
    AsyncOpenAI = None

try:
    import google.generativeai as genai
except ImportError:
    genai = None

class AIService:
    def __init__(self):
        self.openai_client = None
        self.ollama_client = None
        self.ollama_cloud_client = None
        self.gemini_client = None
        self.db = DatabaseService()

        if settings.OPENAI_API_KEY and AsyncOpenAI:
            try:
                self.openai_client = AsyncOpenAI(
                    api_key=settings.OPENAI_API_KEY,
                    timeout=30.0,
                    max_retries=2
                )
                logger.info("AsyncOpenAI client initialized")
            except Exception as e:
                logger.error("Failed to initialize AsyncOpenAI client: %s", str(e))
                logger.debug("Traceback: %s", traceback.format_exc())
                self.openai_client = None

        if ollama:
            self.ollama_client = ollama
            logger.info("Ollama client initialized successfully")

        if settings.OLLAMA_CLOUD_API_KEY:
            try:
                self.ollama_cloud_client = httpx.AsyncClient(
                    base_url=settings.OLLAMA_CLOUD_BASE_URL,
                    headers={
                        'Authorization': f'Bearer {settings.OLLAMA_CLOUD_API_KEY}',
                        'Content-Type': 'application/json'
                    },
                    timeout=30.0,
                    trust_env=False
                )
                logger.info("Ollama Cloud async client initialized successfully")
            except Exception as e:
                logger.error("Failed to initialize Ollama Cloud client: %s", str(e))
                self.ollama_cloud_client = None

        if settings.GEMINI_API_KEY and genai:
            try:
                genai.configure(api_key=settings.GEMINI_API_KEY)
                self.gemini_client = genai
                logger.info("Gemini client initialized successfully")
            except Exception as e:
                logger.error("Failed to initialize Gemini client: %s", str(e))
                logger.debug("Traceback: %s", traceback.format_exc())
                self.gemini_client = None

    async def generate_content(self, request: AIGenerationRequest, tenant_id: int) -> AIGenerationResponse:
        start_time = time.time()

        llm_tier = request.llm_tier if request.llm_tier else settings.DEFAULT_LLM_TIER
        prompt = await self._fill_template_variables(request, tenant_id)

        if llm_tier == "prod":
            response = await self._generate_with_prod_llm(request, tenant_id, prompt)
        else:
            response = await self._generate_with_dev_llm(request, tenant_id, prompt)

        processing_time = time.time() - start_time

        return AIGenerationResponse(
            content=response["content"],
            token_usage=response["token_usage"],
            model_used=response["model_used"],
            processing_time=processing_time,
            prompt=prompt
        )

    async def _generate_with_prod_llm(self, request: AIGenerationRequest, tenant_id: int, prompt: str) -> Dict[str, Any]:
        primary = settings.PROD_LLM_PROVIDER
        secondary = "openai" if primary == "gemini" else "gemini"

        providers = [primary, secondary]

        for provider in providers:
            if provider == "gemini" and self.gemini_client:
                try:
                    return await self._generate_with_gemini(request, tenant_id, prompt)
                except Exception as e:
                    logger.error(f"Prod Gemini API call failed, trying fallback: {e}")
                    continue
            elif provider == "openai" and self.openai_client:
                try:
                    return await self._generate_with_openai(request, tenant_id, prompt)
                except Exception as e:
                    logger.error(f"Prod OpenAI API call failed, trying fallback: {e}")
                    continue

        logger.error("All prod LLM providers failed")
        return {
            "content": "",
            "token_usage": 0,
            "model_used": "fallback/failed"
        }

    async def _generate_with_dev_llm(self, request: AIGenerationRequest, tenant_id: int, prompt: str) -> Dict[str, Any]:
        if settings.DEV_LLM_PROVIDER == "gemini" and self.gemini_client:
            try:
                return await self._generate_with_gemini(request, tenant_id, prompt)
            except Exception as e:
                logger.error(f"Gemini API call failed: {e}")
                pass

        if settings.DEV_LLM_PROVIDER == "ollama-cloud" and self.ollama_cloud_client:
            try:
                return await self._generate_with_ollama_cloud(request, tenant_id, prompt)
            except Exception as e:
                logger.error(f"Ollama Cloud API call failed: {e}")
                pass

        if self.ollama_client:
            try:
                def _sync_ollama():
                    return self.ollama_client.generate(
                        model=settings.DEV_LLM_MODEL,
                        prompt=prompt
                    )

                response = await asyncio.to_thread(_sync_ollama)

                if isinstance(response, dict):
                    content = response.get("response", "")
                    token_usage = response.get("eval_count", 0)
                else:
                    content = str(response)
                    token_usage = 0

                return {
                    "content": content,
                    "token_usage": token_usage,
                    "model_used": f"{settings.DEV_LLM_PROVIDER}/{settings.DEV_LLM_MODEL}"
                }
            except Exception as e:
                logger.error(f"Ollama API call failed: {e}")
                return {
                    "content": "",
                    "token_usage": 0,
                    "model_used": "fallback/failed"
                }
        else:
            return {
                "content": "",
                "token_usage": 0,
                "model_used": "fallback/failed"
            }

    async def _generate_with_ollama_cloud(self, request: AIGenerationRequest, tenant_id: int, prompt: str) -> Dict[str, Any]:
        if self.ollama_cloud_client:
            try:
                response = await self.ollama_cloud_client.post(
                    "/generate",
                    json={
                        "model": settings.DEV_LLM_MODEL,
                        "prompt": prompt,
                        "stream": False
                    }
                )

                response.raise_for_status()
                data = response.json()

                if isinstance(data, dict):
                    content = data.get("response", "")
                    token_usage = data.get("eval_count", 0)
                else:
                    content = str(data)
                    token_usage = 0

                return {
                    "content": content,
                    "token_usage": token_usage,
                    "model_used": f"ollama-cloud/{settings.DEV_LLM_MODEL}"
                }
            except Exception as e:
                logger.error(f"Ollama Cloud API call failed: {e}")
                raise e
        else:
            raise Exception("Ollama Cloud client not initialized")

    async def _generate_with_openai(self, request: AIGenerationRequest, tenant_id: int, prompt: str) -> Dict[str, Any]:
        if self.openai_client:
            try:
                max_tokens = settings.AI_MAX_OUTPUT_TOKENS

                response = await self.openai_client.chat.completions.create(
                    model=settings.PROD_LLM_MODEL,
                    messages=[
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=max_tokens,
                    temperature=0.7
                )

                usage = 0
                if hasattr(response, 'usage') and response.usage:
                    usage = response.usage.total_tokens if hasattr(response.usage, 'total_tokens') else 0

                content = ""
                finish_reason = None
                if hasattr(response, 'choices') and response.choices:
                    choice = response.choices[0]
                    finish_reason = getattr(choice, 'finish_reason', None)
                    if hasattr(choice, 'message') and hasattr(choice.message, 'content') and choice.message.content:
                        content = choice.message.content.strip()

                if finish_reason == 'length':
                    logger.warning(f"OPENAI RESPONSE TRUNCATED: hit max_tokens={max_tokens} limit. Content length: {len(content)} chars. Prompt length: {len(prompt)} chars")
                    continuation = await self._continue_truncated_openai(prompt, content, max_tokens)
                    if continuation:
                        content = content + " " + continuation
                        logger.info(f"OPENAI truncation recovery: appended continuation ({len(continuation)} chars)")

                return {
                    "content": content,
                    "token_usage": usage,
                    "model_used": f"openai/{settings.PROD_LLM_MODEL}"
                }
            except Exception as e:
                logger.error(f"OpenAI API call failed: {e}")
                raise
        else:
            raise Exception("OpenAI client not initialized")

    @staticmethod
    def _model_supports_thinking(model_name: str) -> bool:
        return '2.5' in model_name and 'lite' not in model_name.lower()

    async def _generate_with_gemini(self, request: AIGenerationRequest, tenant_id: int, prompt: str) -> Dict[str, Any]:
        if self.gemini_client:
            try:
                model_name = settings.PROD_GEMINI_MODEL if (request.llm_tier == "prod" and settings.PROD_GEMINI_MODEL) else settings.GEMINI_MODEL
                model = self.gemini_client.GenerativeModel(model_name)

                max_output_tokens = settings.AI_MAX_OUTPUT_TOKENS

                gen_config_kwargs = {
                    "max_output_tokens": max_output_tokens,
                    "temperature": 0.7,
                }
                if self._model_supports_thinking(model_name):
                    gen_config_kwargs["thinking_budget"] = 0

                def _sync_gemini():
                    return model.generate_content(
                        prompt,
                        generation_config=self.gemini_client.types.GenerationConfig(**gen_config_kwargs)
                    )

                response = await asyncio.to_thread(_sync_gemini)

                content = ""
                finish_reason = None
                if response.text:
                    content = response.text.strip()

                if hasattr(response, 'candidates') and response.candidates:
                    candidate = response.candidates[0]
                    finish_reason = getattr(candidate, 'finish_reason', None)
                    finish_reason_name = str(finish_reason) if finish_reason else None

                    if finish_reason_name and 'MAX_TOKENS' in finish_reason_name.upper():
                        logger.warning(f"GEMINI RESPONSE TRUNCATED: hit max_output_tokens={max_output_tokens} limit. Content length: {len(content)} chars. Prompt length: {len(prompt)} chars. Finish reason: {finish_reason_name}")
                        continuation = await self._continue_truncated_gemini(model, model_name, content, max_output_tokens)
                        if continuation:
                            content = content + " " + continuation
                            logger.info(f"GEMINI truncation recovery: appended continuation ({len(continuation)} chars)")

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
                    raise
                return {
                    "content": "",
                    "token_usage": 0,
                    "model_used": "fallback/failed"
                }
        else:
            if request.llm_tier == "prod":
                raise Exception("Gemini client not initialized")
            return {
                "content": "",
                "token_usage": 0,
                "model_used": "fallback/failed"
            }

    async def _continue_truncated_openai(self, original_prompt: str, existing_content: str, max_tokens: int) -> Optional[str]:
        try:
            continuation_prompt = f"{original_prompt}\n\n[Previous output was truncated. Continue from where you left off without repeating any content. The last few words were: ...{existing_content[-50:]}]"
            response = await self.openai_client.chat.completions.create(
                model=settings.PROD_LLM_MODEL,
                messages=[
                    {"role": "user", "content": continuation_prompt}
                ],
                max_tokens=max_tokens,
                temperature=0.7
            )
            if hasattr(response, 'choices') and response.choices:
                choice = response.choices[0]
                if hasattr(choice, 'message') and hasattr(choice.message, 'content') and choice.message.content:
                    continuation = choice.message.content.strip()
                    if continuation:
                        if getattr(choice, 'finish_reason', None) == 'length':
                            logger.warning(f"OpenAI continuation also truncated, returning partial continuation ({len(continuation)} chars)")
                        return continuation
            return None
        except Exception as e:
            logger.error(f"OpenAI continuation call failed: {e}")
            return None

    async def _continue_truncated_gemini(self, model, model_name: str, existing_content: str, max_output_tokens: int) -> Optional[str]:
        try:
            continuation_prompt = f"[Previous output was truncated. Continue from where you left off without repeating any content. The last few words were: ...{existing_content[-50:]}]"

            gen_config_kwargs = {
                "max_output_tokens": max_output_tokens,
                "temperature": 0.7,
            }
            if self._model_supports_thinking(model_name):
                gen_config_kwargs["thinking_budget"] = 0

            def _sync_continuation():
                return model.generate_content(
                    continuation_prompt,
                    generation_config=self.gemini_client.types.GenerationConfig(**gen_config_kwargs)
                )

            response = await asyncio.to_thread(_sync_continuation)
            if response.text:
                continuation = response.text.strip()
                finish_reason_name = None
                if hasattr(response, 'candidates') and response.candidates:
                    fr = getattr(response.candidates[0], 'finish_reason', None)
                    finish_reason_name = str(fr) if fr else None
                if continuation:
                    if finish_reason_name and 'MAX_TOKENS' in finish_reason_name.upper():
                        logger.warning(f"Gemini continuation also truncated, returning partial continuation ({len(continuation)} chars)")
                    return continuation
            return None
        except Exception as e:
            logger.error(f"Gemini continuation call failed: {e}")
            return None

    async def _fill_template_variables(self, request: AIGenerationRequest, tenant_id: int) -> str:
        campaign_type = request.campaign_type

        if not campaign_type and request.template_id is not None:
            template_map = {
                1: "cart_abandonment",
                2: "browse_abandonment",
                3: "post_purchase",
                4: "re_engagement",
                5: "checkout_abandonment"
            }

            campaign_type = template_map.get(request.template_id)

        if not campaign_type:
            template_content = "Generate content based on these variables: "
            for key, value in request.variables.items():
                template_content += f"{key}: {value}; "
            return template_content

        brand_voice = request.variables.get("brand_tone")
        if not brand_voice:
            brand_voice = "friendly"

        prompt_template = await self.db.get_prompt_template(campaign_type, tenant_id, brand_voice)

        if not prompt_template:
            template_content = "Generate content based on these variables: "
            for key, value in request.variables.items():
                template_content += f"{key}: {value}; "
            return template_content

        tenant = await self.db.get_tenant(tenant_id)

        tenant_config = {}
        if tenant:
            tenant_config = getattr(tenant, 'config_json', {})
            if not isinstance(tenant_config, dict):
                tenant_config = {}

        combined_variables = request.variables.copy()

        if "brand_voice" not in combined_variables and brand_voice:
            combined_variables["brand_voice"] = brand_voice

        tenant_defaults = {
            "your_company": tenant_config.get("company_name", tenant.name if tenant and hasattr(tenant, 'name') and tenant.name else "Your Company"),
            "your_name": tenant_config.get("owner_name", "Your Name"),
            "your_title": tenant_config.get("owner_title", "Your Title"),
            "your_phone": tenant_config.get("company_phone", "Your Phone"),
            "your_email": tenant_config.get("company_email", tenant_config.get("from_email", "your.email@company.com")),
            "website": tenant_config.get("company_website", "www.yourcompany.com"),
            "product_solution": tenant_config.get("product_name", "our product/solution"),
            "business_goal": tenant_config.get("business_goal", "specific business goals"),
        }

        for key, value in tenant_defaults.items():
            if key not in combined_variables:
                combined_variables[key] = value

        system_prompt = prompt_template.get("system_prompt", "")
        user_template = prompt_template.get("user_template", "")

        if not user_template:
            user_template = prompt_template.get("body_template", "")

        if not user_template:
            campaign_type = request.campaign_type or "general"
            user_template = f"Generate a {campaign_type} email for the customer."

        for key, value in combined_variables.items():
            system_prompt = system_prompt.replace(f"{{{key}}}", str(value))

        filled_template = user_template
        for key, value in combined_variables.items():
            filled_template = filled_template.replace(f"{{{key}}}", str(value))

        full_prompt = f"{system_prompt}\n\n{filled_template}" if system_prompt else filled_template
        return full_prompt

    async def generate_post_purchase_bridge(
        self,
        product_name: str,
        brand_voice: str,
        tenant_id: int
    ) -> str:
        try:
            valid_voices = ["minimal", "friendly", "professional", "playful"]
            if brand_voice not in valid_voices:
                logger.warning(f"Invalid brand_voice '{brand_voice}', falling back to 'friendly'")
                brand_voice = "friendly"

            prompt_template = await self.db.get_prompt_template("post_purchase", tenant_id, brand_voice)

            if not prompt_template:
                logger.warning(f"No prompt template found for post_purchase/{brand_voice}, using fallback")
                return self._get_fallback_bridge_content(product_name, brand_voice)

            system_prompt = prompt_template.get("system_prompt", "")
            user_template = prompt_template.get("user_template", "")

            if not user_template:
                logger.warning(f"Empty user template for post_purchase/{brand_voice}, using fallback")
                return self._get_fallback_bridge_content(product_name, brand_voice)

            filled_template = user_template.replace("{product_name}", str(product_name))

            full_prompt = f"{system_prompt}\n\n{filled_template}" if system_prompt else filled_template

            request = AIGenerationRequest(
                prompt=full_prompt,
                variables={"product_name": product_name},
                llm_tier="dev"
            )

            response = await self.generate_content(request, tenant_id)

            return response.content

        except Exception as e:
            logger.error(f"Failed to generate post-purchase bridge content: {e}")
            return self._get_fallback_bridge_content(product_name, brand_voice)

    def _get_fallback_bridge_content(self, product_name: str, brand_voice: str) -> str:
        fallbacks = {
            "minimal": f"Your {product_name} is being prepared. View the curated accessories below that complement your purchase.",
            "friendly": f"We're so excited to get your {product_name} ready for you! While we work on that, check out these perfect pairings we've picked out just for you.",
            "professional": f"We are currently processing your order for the {product_name}. To enhance your experience, we invite you to explore the selected accessories below.",
            "playful": f"Great taste! Your {product_name} is getting ready for its big debut. Want to level up? Check out these cool add-ons we found for you!"
        }

        return fallbacks.get(brand_voice, fallbacks["friendly"])

ai_service = AIService()
