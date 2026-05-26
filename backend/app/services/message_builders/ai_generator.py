"""
AI content generation with fallback handling.
"""

import logging
from typing import Dict, Any, Optional

from app.core.config import settings
from app.models.ai import AIGenerationRequest

logger = logging.getLogger(__name__)


class AIContentGenerator:
    """
    Handles AI content generation with template-based fallback.
    """
    
    def __init__(self, ai_client=None):
        self.ai = ai_client
        self.logger = logging.getLogger(self.__class__.__name__)
    
    async def generate(
        self,
        campaign_type: str,
        variables: Dict[str, Any],
        store: Dict[str, Any],
        template_id: int = 0
    ) -> Dict[str, Any]:
        """
        Generate content using AI or fallback to templates.
        
        Args:
            campaign_type: Type of campaign
            variables: Template variables
            store: Store configuration
            template_id: Template ID for mapping
            
        Returns:
            Dictionary with success status and email content
        """
        try:
            from app.services.platform_safety_service import PlatformSafetyService
            if await PlatformSafetyService.is_system_paused():
                self.logger.info("System is paused, using static minimal template")
                return await self._generate_static_content(campaign_type, variables)

            # Check if AI message limit is exceeded
            store_id = store.get('id')
            if store_id:
                from app.services.cost_control_service import CostControlService
                from uuid import UUID
                try:
                    store_uuid = UUID(str(store_id)) if not isinstance(store_id, UUID) else store_id
                    limit_check = await CostControlService.check_ai_message_cap(store_uuid)
                    if not limit_check['can_send']:
                        self.logger.info(f"AI limit exceeded for store {store_id}, using static minimal template")
                        return await self._generate_static_content(campaign_type, variables)
                except Exception as e:
                    self.logger.warning(f"Failed to check AI limit for store {store_id}: {e}")
            
            if not self.ai:
                # Fallback: generate basic content without AI
                self.logger.warning("No AI client available, using template fallback")
                return await self._generate_fallback(campaign_type, variables)
            
            # Map template_id to campaign_type for the new API
            template_map = {
                1: "cart_abandonment",
                2: "browse_abandonment",
                3: "post_purchase",
                4: "re_engagement",
                5: "checkout_abandonment"
            }
            mapped_campaign_type = template_map.get(template_id, campaign_type)
            
            # Create AI generation request
            request = AIGenerationRequest(
                campaign_type=mapped_campaign_type,
                variables=variables,
                llm_tier=settings.DEFAULT_LLM_TIER
            )
            
            # Get tenant_id from store
            self.logger.info(f"[DEBUG] Store object: id={store.get('id')}, domain={store.get('domain')}, name={store.get('name')}")
            self.logger.info(f"[DEBUG] Store keys: {list(store.keys()) if store else 'None'}")
            tenant_id = store.get("tenant_id")
            self.logger.info(f"[DEBUG] tenant_id from store: {tenant_id}")
            if not tenant_id:
                self.logger.warning(f"No tenant_id found for store {store.get('id')}. Using template-based content.")
                return await self._generate_fallback(campaign_type, variables)
            
            self.logger.info(f"Generating AI content for tenant {tenant_id} with campaign {mapped_campaign_type}")
            self.logger.info(f"Using LLM tier: {request.llm_tier}")
            
            response = await self.ai.generate_content(request, tenant_id)
            
            self.logger.info(f"AI content generation completed. Model: {getattr(response, 'model_used', 'Unknown')}")
            
            # Extract and format content
            generated_content = response.content

            if not generated_content or generated_content.strip() == "" or getattr(response, 'model_used', '') == 'fallback/failed':
                self.logger.warning(f"AI generation returned empty/failed content (model: {getattr(response, 'model_used', 'unknown')}), falling back to static content")
                return await self._generate_static_content(campaign_type, variables)

            if generated_content and not generated_content.rstrip().endswith(('.', '!', '?', '"', "'", ')')):
                self.logger.warning(f"AI content may be truncated - does not end with sentence-ending punctuation. Last 50 chars: ...{generated_content[-50:]}")

            # Track AI cost only when generation succeeded
            if store_id:
                try:
                    from uuid import UUID
                    store_uuid = UUID(str(store_id)) if not isinstance(store_id, UUID) else store_id
                    await CostControlService.record_ai_message(store_uuid)
                    self.logger.info(f"AI message tracked for store {store_id}")
                except Exception as e:
                    self.logger.warning(f"Failed to track AI message cost for store {store_id}: {e}")

            # Get template from database to wrap AI content
            # Use brand_tone from variables (set from store's brand_tone in DB)
            self.logger.info(f"[DEBUG] Variables keys for template lookup: {list(variables.keys()) if variables else 'None'}")
            brand_tone = variables.get("brand_tone")
            self.logger.info(f"[DEBUG] brand_tone from variables: {brand_tone}")
            if not brand_tone:
                self.logger.info(f"[DEBUG] No brand_tone found, using default 'friendly'")
                brand_tone = "friendly"
            from app.services.enhanced_ai_agent import enhanced_ai_agent_service
            template = await enhanced_ai_agent_service._get_content_template(campaign_type, brand_tone)
            
            if template and template.get("body_tpl"):
                # Insert AI content into template's ai_generated_body placeholder
                variables["ai_generated_body"] = self._format_body(generated_content, campaign_type, variables)
                body = enhanced_ai_agent_service._fill_template(template["body_tpl"], variables)
                self.logger.info(f"Wrapped AI content in template for {campaign_type}")
            else:
                # Fallback to raw AI content if no template
                body = self._format_body(generated_content, campaign_type, variables)
                self.logger.warning(f"No template found for {campaign_type}, using raw AI content")
            
            # Use template subject if available, otherwise extract from AI content
            if template and template.get("subject_tpl"):
                subject = enhanced_ai_agent_service._fill_template(template["subject_tpl"], variables)
                self.logger.info(f"Using template subject for {campaign_type}: {subject}")
            else:
                subject = self._extract_subject(generated_content, campaign_type, variables)
            
            # Format as email
            email_content = {
                "subject": subject,
                "body": body
            }
            
            # Get template ID for tracking
            template_id = template.get("id") if template else None
            
            return {
                "success": True,
                "email": email_content,
                "template_id": template_id,
                "model": response.model_used,
                "prompt": response.prompt,
                "latency_ms": int(response.processing_time * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"AI content generation failed: {str(e)}", exc_info=True)
            return await self._generate_fallback(campaign_type, variables)
    
    async def _generate_fallback(
        self,
        campaign_type: str,
        variables: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate fallback content when AI is unavailable.
        Uses database templates if available, otherwise uses hardcoded fallbacks.
        
        For post_purchase and other campaigns with direct templates in ai_prompt_templates,
        we use the user_template as the ai_generated_body.
        
        Args:
            campaign_type: Type of campaign
            variables: Template variables
            
        Returns:
            Dictionary with email content
        """
        from app.services.enhanced_ai_agent import enhanced_ai_agent_service
        from app.db import engine
        from sqlalchemy import text
        
        customer_name = variables.get("customer_name", "there")
        product_name = variables.get("product_name", "our products")
        store_name = variables.get("store_name", "The Team")
        brand_tone = variables.get("brand_tone")
        if not brand_tone:
            brand_tone = "friendly"
        
        # Try to get AI prompt template for direct content (for campaigns with direct templates)
        ai_generated_body = None
        try:
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT user_template 
                        FROM ai_prompt_templates 
                        WHERE campaign_type = :campaign_type 
                        AND brand_voice = :brand_voice
                    """),
                    {"campaign_type": campaign_type, "brand_voice": brand_tone}
                )
                row = result.fetchone()
                if row and row[0]:
                    # Fill the user_template with variables to create ai_generated_body
                    ai_generated_body = enhanced_ai_agent_service._fill_template(row[0], variables)
                    self.logger.info(f"Using ai_prompt_templates user_template for {campaign_type}/{brand_tone}")
        except Exception as e:
            self.logger.warning(f"Could not fetch AI prompt template: {e}")
        
        # If no AI template, use fallback content
        if not ai_generated_body:
            ai_generated_body = f"""Hi {customer_name},

We noticed your interest in {product_name}.

Best regards,
{store_name}"""
            self.logger.info(f"Using hardcoded fallback content for {campaign_type}")
        
        # Set ai_generated_body in variables for template filling
        variables["ai_generated_body"] = ai_generated_body
        
        # Try to get content template from database
        template = await enhanced_ai_agent_service._get_content_template(campaign_type, brand_tone)
        
        if template and template.get("subject_tpl"):
            # Use template subject
            subject = enhanced_ai_agent_service._fill_template(template["subject_tpl"], variables)
            self.logger.info(f"Using template subject for {campaign_type}/{brand_tone}: {subject}")
        else:
            # Default subjects fallback
            subjects = {
                "cart_abandonment": f"Don't forget about {product_name} in your cart!",
                "browse_abandonment": f"Your favorite {product_name} is still available",
                "post_purchase": "Thank you for your purchase!",
                "re_engagement": f"We miss you at {store_name}",
                "checkout_abandonment": f"Complete your purchase at {store_name}"
            }
            subject = subjects.get(campaign_type, "Important update from our store")
            self.logger.info(f"Using fallback subject for {campaign_type}: {subject}")
        
        # Try to use template body if available
        if template and template.get("body_tpl"):
            body = enhanced_ai_agent_service._fill_template(template["body_tpl"], variables)
            self.logger.info(f"Using template body for {campaign_type}/{brand_tone}")
        else:
            # If no content template, use ai_generated_body directly
            body = ai_generated_body
            self.logger.warning(f"No content template found for {campaign_type}, using ai_generated_body directly")
        
        email_content = {
            "subject": subject,
            "body": body
        }
        
        self.logger.info(f"Generated fallback content for {campaign_type}")
        
        # Get template ID for tracking
        template_id = template.get("id") if template else None
        
        return {
            "success": True,
            "email": email_content,
            "template_id": template_id,
            "model": "fallback/template",
            "prompt": "",
            "latency_ms": 0
        }
    
    async def _generate_static_content(
        self,
        campaign_type: str,
        variables: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Generate static content using minimal brand voice template when AI limit is exceeded.
        Replaces {ai_generated_body} with hardcoded static text.
        
        Args:
            campaign_type: Type of campaign
            variables: Template variables
            
        Returns:
            Dictionary with email content using minimal template
        """
        from app.services.enhanced_ai_agent import enhanced_ai_agent_service
        
        # 1. Get minimal brand voice template from content_templates
        template = await enhanced_ai_agent_service._get_content_template(
            campaign_type, 
            brand_voice="minimal"
        )
        
        if not template:
            self.logger.warning(f"No minimal template found for {campaign_type}, using fallback")
            return await self._generate_fallback(campaign_type, variables)
        
        # 2. Define static content for each campaign type (hardcoded, no AI)
        static_content_map = {
            'cart_abandonment': 'You left items in your cart. Complete your purchase to secure them.',
            'browse_abandonment': 'You recently viewed this item. It\'s still available.',
            'checkout_abandonment': 'Your checkout was not completed. Resume now to finalize your order.',
            'post_purchase': 'Your order is being prepared. View recommended accessories below.',
            're_engagement': 'New arrivals are available. See what\'s new since your last visit.'
        }
        
        # 3. Get static content for this campaign type
        static_body_content = static_content_map.get(
            campaign_type, 
            'Thank you for your interest in our products.'
        )
        
        # 4. Fill ai_generated_body with static content
        variables['ai_generated_body'] = static_body_content
        
        # 5. Generate product_images_section (same as AI flow)
        product_images_section = enhanced_ai_agent_service._generate_product_images_section(
            variables, 
            campaign_type
        )
        variables['product_images_section'] = product_images_section
        
        # 6. Fill subject template
        subject = enhanced_ai_agent_service._fill_template(
            template['subject_tpl'], 
            variables
        )
        
        # 7. Fill body template (this replaces {ai_generated_body} with static content)
        html_body = enhanced_ai_agent_service._fill_template(
            template['body_tpl'], 
            variables
        )
        
        self.logger.info(f"Generated static content for {campaign_type} using minimal template")
        
        return {
            'success': True,
            'email': {
                'subject': subject,
                'body': html_body
            },
            'template_id': template.get('id'),
            'is_static': True,
            'model': 'static/template',
            'prompt': '',
            'latency_ms': 0
        }
    
    def _extract_subject(
        self,
        generated_content: str,
        campaign_type: str,
        variables: Dict[str, Any]
    ) -> str:
        """
        Extract subject line from generated content or use fallback.
        
        Args:
            generated_content: AI generated content
            campaign_type: Type of campaign
            variables: Template variables
            
        Returns:
            Subject line string
        """
        # Try to extract subject from generated content
        # Look for patterns like "Subject: ..." or first line
        if generated_content:
            lines = generated_content.strip().split('\n')
            if lines:
                first_line = lines[0].strip()
                # Remove common prefixes
                for prefix in ["Subject:", "Title:", "Subject Line:"]:
                    if first_line.lower().startswith(prefix.lower()):
                        return first_line[len(prefix):].strip()
                
                # If first line is short, use it as subject
                if len(first_line) < 100 and first_line:
                    return first_line
        
        # Fallback to default subjects
        product_name = variables.get("product_name", "our products")
        store_name = variables.get("store_name", "our store")
        
        subjects = {
            "cart_abandonment": f"Don't forget about {product_name} in your cart!",
            "browse_abandonment": f"Your favorite {product_name} is still available",
            "post_purchase": "Thank you for your purchase!",
            "re_engagement": f"We miss you at {store_name}",
            "checkout_abandonment": f"Your checkout is incomplete"
        }
        
        return subjects.get(campaign_type, "Important update from our store")
    
    def _format_body(
        self,
        generated_content: str,
        campaign_type: str,
        variables: Dict[str, Any]
    ) -> str:
        """
        Format generated content as email body.
        
        Args:
            generated_content: AI generated content
            campaign_type: Type of campaign
            variables: Template variables
            
        Returns:
            Formatted body string
        """
        if not generated_content:
            # Return fallback body
            customer_name = variables.get("customer_name", "there")
            product_name = variables.get("product_name", "our products")
            store_name = variables.get("store_name", "The Team")
            
            return f"""Hi {customer_name},

We noticed your interest in {product_name}.

Best regards,
{store_name}"""
        
        # Clean up the content
        body = generated_content.strip()
        
        # Remove subject line if it was included
        lines = body.split('\n')
        if lines:
            first_line = lines[0].strip()
            for prefix in ["Subject:", "Title:", "Subject Line:"]:
                if first_line.lower().startswith(prefix.lower()):
                    body = '\n'.join(lines[1:]).strip()
                    break
        
        return body
