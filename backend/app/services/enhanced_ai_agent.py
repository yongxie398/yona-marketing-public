import asyncio
from datetime import datetime, timezone
import logging
import re
from typing import Dict, Any, Optional
import uuid
from uuid import UUID

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.services.customer_state_machine import CustomerStateManager
from app.services.pre_send_validator import PreSendValidator
from app.services.decision_persistence import DecisionPersistence
from app.services.messaging_service import messaging_service
from app.services.message_builders import (
    VariableBuilderFactory,
    MessageBuilderContext,
    AIContentGenerator,
)
from app.models.ai import AIGenerationRequest
from app.utils.markdown_sanitizer import sanitize_email_content
from app.services.redaction_guard import RedactionGuard

class EnhancedAIAgentService:
    """Enhanced AI Agent Service for message generation and campaign execution"""
    
    def __init__(self, db_service, ai_client):
        self.db = db_service
        self.customer_state_manager = CustomerStateManager(db_service)
        self.pre_send_validator = PreSendValidator(db_service)
        self.decision_persistence = DecisionPersistence(db_service)
        self.ai = ai_client
        self.logger = logger
    
    async def _queue_message_for_execution_with_validation(self, decision_id: str, context: Dict):
        """Queue message for execution with pre-send validation"""
        
        # Perform pre-send validation
        validation_result = await self.pre_send_validator.validate(decision_id)
        
        if not validation_result["approved"]:
            # Log the validation failure
            await self._log_validation_failure(decision_id, validation_result)
            return
        
        # Validation passed - proceed with execution
        await self._execute_message(decision_id, context)
    
    async def _execute_message(self, decision_id: str, context: Dict) -> Optional[UUID]:
        """Execute the message after validation"""
        from app.services.email_service import email_service
        from app.services.rate_limiter import rate_limiter
        from datetime import datetime
        
        # 1. Get the decision details from the database
        decision = await self.decision_persistence.get_decision(decision_id)
        if not decision:
            error_msg = f"Decision {decision_id} not found for message execution"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # 2. Get context information
        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        store_domain = context.get("store", {}).get("domain")
        
        if not customer_id or not store_id:
            error_msg = f"Missing customer or store ID in context for decision {decision_id}"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        if RedactionGuard.is_redacted(context.get("customer", {})):
            logger.info(f"Skipping message for redacted customer {customer_id}, decision {decision_id}")
            return None
        
        # 3. Check rate limits before proceeding
        # Check store-level limits
        if not rate_limiter.is_allowed("store", str(store_id)):
            error_msg = f"Rate limit exceeded for store {store_id}"
            logger.warning(error_msg)
            raise RuntimeError(error_msg)
        
        # Check system-wide limits
        if not rate_limiter.is_allowed("system", "global"):
            error_msg = "System-wide rate limit exceeded"
            logger.warning(error_msg)
            raise RuntimeError(error_msg)
        
        # Check provider-level limits
        from app.services.email_service import email_service
        provider_id = email_service.email_provider
        if not rate_limiter.is_allowed("provider", f"provider:{provider_id}"):
            error_msg = f"{provider_id.capitalize()} provider rate limit exceeded"
            logger.warning(error_msg)
            raise RuntimeError(error_msg)
        
        # 3. Rebuild store context to get fresh merchant_email and support_email
        # This is needed because ai_contexts stores a snapshot that may not have merchant_email
        from app.services.context_assembler import ContextAssembler
        from app.services.database_service import DatabaseService
        db = DatabaseService()
        assembler = ContextAssembler(db)
        fresh_store_context = await assembler._build_store_context(store_id)
        merchant_email = fresh_store_context.get("merchant_email")
        support_email = fresh_store_context.get("support_email")
        logger.info(f"[MERCHANT EMAIL] Fresh merchant_email from store: {merchant_email}")
        logger.info(f"[MERCHANT EMAIL] Fresh support_email from store: {support_email}")
        
        # Update context with fresh store data (including merchant_email and support_email)
        if "store" not in context:
            context["store"] = {}
        context["store"]["merchant_email"] = merchant_email
        context["store"]["support_email"] = support_email
        logger.info(f"[MERCHANT EMAIL] Updated context store with merchant_email: {merchant_email}")
        
        # 4. Generate personalized message content
        # Now uses updated context with fresh merchant_email for template variables
        content_result = await self._generate_message_content(decision, context)
        if not content_result.get("success"):
            error_msg = f"Failed to generate content for decision {decision_id}: {content_result.get('error')}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        
        # 5. Prepare email content
        email_data = content_result.get("email")
        from_email = context.get("store", {}).get("from_email", "noreply@yonamark.com")
        
        # LOG: Print context structure
        logger.info(f"LOG: Context structure for decision {decision_id}: {type(context).__name__}")
        if isinstance(context, dict):
            logger.info(f"LOG: Context top-level keys for decision {decision_id}: {list(context.keys())}")
            for key, value in context.items():
                logger.info(f"LOG: Context key '{key}' type: {type(value).__name__}, value: {value if len(str(value)) < 200 else str(value)[:200] + '...'}")
        
        # Extract email with logging
        customer_data = context.get("customer", {})
        to_email = customer_data.get("email")
        
        # LOG: Print email extraction info
        logger.info(f"LOG: Extracted email for decision {decision_id}: {to_email}")
        logger.info(f"LOG: Customer data for decision {decision_id}: {customer_data}")
        
        if not to_email:
            logger.error(f"Missing customer email for decision {decision_id}")
            return None
        
        # 5. Create message record first (to get message_id for tracking)
        from app.models.communication import MessageCreateInternal
        from uuid import UUID
        
        # Check if IDs are already UUID objects
        if not isinstance(store_id, UUID):
            store_id = UUID(store_id)
        if not isinstance(customer_id, UUID):
            customer_id = UUID(customer_id)
        if not isinstance(decision_id, UUID):
            decision_id = UUID(decision_id)
        
        # Get template ID from content result
        template_id = content_result.get("template_id")
        
        # Get campaign type from decision
        campaign_type = decision.get("campaign_type")
        
        # Create initial message record with pending status
        message_data = MessageCreateInternal(
            store_id=store_id,
            customer_id=customer_id,
            decision_id=decision_id,
            channel="email",
            status="pending",
            subject=email_data.get("subject"),
            content=email_data.get("body"),
            content_template_id=UUID(template_id) if template_id else None,
            campaign_type=campaign_type,
            is_ai_generated=not content_result.get('is_static', False)  # False if static template used
        )
        
        # Create the message record in database to get message_id
        message = await self.db.create_message(message_data)
        message_id = message.id
        logger.info(f"Message {message_id} created with pending status for tracking")
        
        # 6. Add open tracking pixel to email body
        email_body = email_data.get("body", "")
        email_body_with_tracking = self._add_open_tracking_pixel(
            html_content=email_body,
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type
        )
        
        # 7. Send email with link tracking using MessagingService
        # This transforms checkout/product links to tracking URLs
        store_domain = context.get("store", {}).get("domain")
        campaign_type = decision.get("campaign_type", "cart_abandonment")
        
        send_result = await messaging_service.send_tracked_email(
            message_data={
                "tenant_id": 1,  # TODO: Get from context
                "lead_id": None,  # TODO: Map from customer_id if needed
                "to_email": to_email,
                "subject": email_data.get("subject"),
                "content": email_body_with_tracking,
                "merchant_email": merchant_email  # Pass merchant email for reply_to
            },
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            store_domain=store_domain
        )

        # 7. Update message record with delivery status
        message_status = "sent" if send_result["status"] == "success" else "failed"
        
        # Update message using direct SQL since update_message_status expects provider message_id
        from sqlalchemy import text
        from app.db import engine
        from sqlalchemy.orm import Session
        
        def _sync():
            with Session(engine) as session:
                update_query = text("""
                    UPDATE messages 
                    SET status = :status,
                        sent_at = :sent_at
                    WHERE id = :message_id
                    RETURNING id
                """)
                result = session.execute(
                    update_query,
                    {
                        "status": message_status,
                        "sent_at": datetime.now(timezone.utc) if send_result["status"] == "success" else None,
                        "message_id": str(message_id)
                    }
                )
                updated = result.fetchone()
                session.commit()
                if updated:
                    logger.info(f"Message {message_id} status updated to {message_status}")
                else:
                    logger.warning(f"Failed to update message {message_id} status")
        await asyncio.to_thread(_sync)
        
        # Log the message creation and status
        logger.info(f"Message {message_id} updated with status: {message_status}")
        logger.info(f"Send result details: {send_result}")
        if send_result.get('status') != 'success':
            logger.error(f"Message failure details: {send_result.get('error_details')}")
            raise Exception(f"Email sending failed for message {message_id}: {send_result.get('error_details', 'Unknown error')}")
        logger.info(f"Message {message_id} sent successfully with tracking for decision {decision_id}")

        return message_id

    async def _generate_message_content(self, decision: Dict, context: Dict):
        """
        Generate personalized message content based on decision.
        
        This method uses the Strategy Pattern with VariableBuilder classes
        to handle different campaign types cleanly.
        """
        logger.info("=" * 60)
        logger.info("_generate_message_content STARTED")
        logger.info("=" * 60)
        
        campaign_type = decision.get("campaign_type")
        logger.info(f"_generate_message_content: campaign_type={campaign_type}")
        
        # DEBUG: Log customer context to trace first_name
        customer = context.get("customer", {})
        logger.info(f"[DEBUG AI AGENT] Customer from context: {customer}")
        logger.info(f"[DEBUG AI AGENT] Customer first_name: {customer.get('first_name', 'NOT FOUND')}")
        
        # Use unified flow for ALL campaign types including post_purchase
        # The unified flow uses: VariableBuilder -> AI Generator -> Template Filling
        logger.info(f"Using unified flow for campaign_type={campaign_type}")
        
        # Get the appropriate variable builder using factory pattern
        builder = VariableBuilderFactory.get_builder(campaign_type)
        
        # Create builder context
        builder_context = MessageBuilderContext(
            context=context,
            service=self,
            campaign_type=campaign_type
        )
        
        # Build variables for the campaign
        logger.info(f"[DEBUG] Building variables with builder: {builder.__class__.__name__}")
        logger.info(f"[DEBUG] Builder context campaign_type: {builder_context.campaign_type}")
        variables = await builder.build(builder_context)
        logger.info(f"[DEBUG] Variables built successfully. Keys: {list(variables.keys()) if variables else 'None'}")
        logger.info(f"[DEBUG] Variable sample - customer_name: {variables.get('customer_name', 'N/A')}, store_name: {variables.get('store_name', 'N/A')}")
        
        # Get template ID for AI generation
        template_id = self._get_template_id(campaign_type)
        
        # Generate content using AI with fallback
        ai_generator = AIContentGenerator(self.ai)
        store = context.get("store", {})
        
        content_result = await ai_generator.generate(
            campaign_type=campaign_type,
            variables=variables,
            store=store,
            template_id=template_id
        )
        
        # Log if static content was used (AI limit exceeded)
        if content_result.get('is_static'):
            logger.info(f"STATIC TEMPLATE USED for {campaign_type} - AI limit exceeded for store {store.get('id')}")
        else:
            logger.info(f"AI CONTENT USED for {campaign_type}")
        
        # Log AI generation to database for analytics
        try:
            from app.services.database_service import DatabaseService
            await DatabaseService.create_ai_generation({
                "decision_id": decision.get("id"),
                "model": content_result.get("model", "unknown"),
                "prompt": content_result.get("prompt", "")[:2000],
                "generated_subject": content_result.get("email", {}).get("subject", ""),
                "generated_body": content_result.get("email", {}).get("body", "")[:8000],
                "latency_ms": content_result.get("latency_ms", 0)
            })
            logger.info(f"AI generation logged for decision {decision.get('id')}")
        except Exception as e:
            logger.warning(f"Failed to log AI generation: {e}")
        
        return content_result
    
    def _get_template_id(self, campaign_type: str) -> int:
        """Get template ID based on campaign type"""
        template_map = {
            "cart_abandonment": 1,
            "browse_abandonment": 2,
            "post_purchase": 3,
            "re_engagement": 4,
            "checkout_abandonment": 5
        }
        return template_map.get(campaign_type, 0)
    
    async def _get_content_template(self, campaign_type: str, brand_voice: str) -> Optional[Dict[str, str]]:
        """Get brand-specific content template from database"""
        try:
            from sqlalchemy import text
            from app.db import engine
            
            def _sync():
                with engine.connect() as conn:
                    result = conn.execute(
                        text("""
                            SELECT id, subject_tpl, body_tpl
                            FROM content_templates
                            WHERE campaign_type = :campaign_type
                            AND brand_voice = :brand_voice
                        """),
                        {
                            "campaign_type": campaign_type,
                            "brand_voice": brand_voice
                        }
                    )
                    row = result.fetchone()
                    if row:
                        return {
                            "id": str(row[0]),
                            "subject_tpl": row[1] or "",
                            "body_tpl": row[2] or ""
                        }
                return None
            return await asyncio.to_thread(_sync)
        except Exception as e:
            self.logger.error(f"Error getting content template: {e}")
            return None
    
    def _fill_template(self, template: str, variables: Dict, add_product_image: bool = False) -> str:
        """Fill template variables with actual values"""
        result = template

        # Log order-related variables for debugging
        order_vars = {k: v for k, v in variables.items() if 'order' in k.lower()}
        if order_vars:
            logger.info(f"_fill_template: Order variables: {order_vars}")

        for key, value in variables.items():
            placeholder = f"{{{key}}}"
            if placeholder in result:
                logger.info(f"_fill_template: Replacing {placeholder} with '{value}'")
                result = result.replace(placeholder, str(value))

        # Replace button placeholders with styled HTML buttons (not raw URLs)
        checkout_url = variables.get("checkout_url", "")
        if checkout_url:
            # Create styled button HTML instead of showing raw URL
            button_html = f'<a href="{checkout_url}" style="display:inline-block;padding:12px 30px;background-color:#007bff;color:#ffffff;text-decoration:none;border-radius:5px;font-weight:bold;">Complete My Purchase</a>'
            result = result.replace("[Complete Order]", button_html)
            result = result.replace("[Rescue Your Cart]", button_html)
            result = result.replace("[Complete Purchase]", button_html)
        else:
            # Remove placeholders if no checkout URL available
            result = result.replace("[Complete Order]", "")
            result = result.replace("[Rescue Your Cart]", "")
            result = result.replace("[Complete Purchase]", "")

        return result
    
    def _generate_product_images_section(self, variables: Dict, campaign_type: str = "cart_abandonment") -> str:
        """Generate product images HTML section for template placeholder.
        
        This method generates the HTML for product images that will be inserted
        into templates via the {product_images_section} placeholder.
        
        For cart_abandonment: images are clickable links to checkout
        For post_purchase: images link to order_url if available
        """
        import json
        
        product_images_str = variables.get("product_images", "[]")
        checkout_url = variables.get("checkout_url", "")
        order_url = variables.get("order_url", "")
        
        try:
            product_images = json.loads(product_images_str) if product_images_str else []
        except Exception as e:
            self.logger.error(f"Failed to parse product_images: {e}")
            product_images = []
        
        if not product_images:
            self.logger.warning("No product images found, returning empty section")
            return ""
        
        num_images = len(product_images)
        
        # Determine link URL based on campaign type
        if campaign_type in ["cart_abandonment", "checkout_abandonment"] and checkout_url:
            link_url = checkout_url
            clickable = True
        elif campaign_type == "post_purchase" and order_url:
            link_url = order_url
            clickable = True
        else:
            clickable = False
        
        # Build image HTML based on number of images
        if num_images == 1:
            img = product_images[0]
            if clickable:
                images_html = f'<div style="text-align:center;margin:20px 0;"><a href="{link_url}"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a></div>'
            else:
                images_html = f'<div style="text-align:center;margin:20px 0;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></div>'
        elif num_images == 2:
            images_html = '<div style="text-align:center;margin:20px 0;">'
            for img in product_images:
                if clickable:
                    images_html += f'<a href="{link_url}" style="display:inline-block;margin:0 10px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:200px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                else:
                    images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:200px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:0 10px;display:inline-block;"/>'
            images_html += '</div>'
        else:  # 3 or more images
            images_html = '<div style="text-align:center;margin:20px 0;">'
            for img in product_images:
                if clickable:
                    images_html += f'<a href="{link_url}" style="display:inline-block;margin:5px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                else:
                    images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:5px;display:inline-block;"/>'
            images_html += '</div>'
        
        self.logger.info(f"Generated product_images_section with {num_images} images for {campaign_type}")
        return images_html
    
    def _add_product_images_to_html(self, html_content: str, variables: Dict, campaign_type: str = "cart_abandonment") -> str:
        """Add product images to HTML content - positioned right after greeting
        
        For cart_abandonment and post_purchase: images are handled via template placeholder {product_images_section}
        This method is now only used for other campaign types like browse_abandonment.
        """
        import json
        import re
        
        # For cart_abandonment, checkout_abandonment, and post_purchase campaigns, images are handled via template placeholder
        # Don't auto-insert images - let the template handle it
        if campaign_type in ["cart_abandonment", "checkout_abandonment", "post_purchase"]:
            self.logger.info(f"{campaign_type} campaign: skipping auto image insertion, using template placeholder")
            return html_content
        
        product_images_str = variables.get("product_images", "[]")
        checkout_url = variables.get("checkout_url", "")
        
        self.logger.info(f"_add_product_images_to_html called for {campaign_type} with checkout_url: {checkout_url[:80] if checkout_url else 'EMPTY'}")
        self.logger.info(f"product_images_str: {product_images_str[:200] if product_images_str else 'EMPTY'}")
        
        try:
            product_images = json.loads(product_images_str) if product_images_str else []
        except Exception as e:
            self.logger.error(f"Failed to parse product_images: {e}")
            product_images = []
        
        if not product_images:
            self.logger.warning("No product images found, skipping image insertion")
            return html_content
        
        # Build image grid HTML based on campaign type
        num_images = len(product_images)
        
        if campaign_type == "cart_abandonment" and checkout_url:
            # Cart abandonment: clickable images linking to checkout
            if num_images == 1:
                img = product_images[0]
                images_html = f'<div style="text-align:center;margin:20px 0;"><a href="{checkout_url}"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a></div>'
            elif num_images == 2:
                images_html = '<div style="text-align:center;margin:20px 0;">'
                for img in product_images:
                    images_html += f'<a href="{checkout_url}" style="display:inline-block;margin:0 10px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:200px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                images_html += '</div>'
            else:
                images_html = '<div style="text-align:center;margin:20px 0;">'
                for img in product_images:
                    images_html += f'<a href="{checkout_url}" style="display:inline-block;margin:5px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                images_html += '</div>'
            self.logger.info(f"Generated clickable images_html with {len(product_images)} images for cart_abandonment")
        else:
            # Post-purchase or no checkout_url: display images without links
            if num_images == 1:
                img = product_images[0]
                images_html = f'<div style="text-align:center;margin:20px 0;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></div>'
            elif num_images == 2:
                images_html = '<div style="text-align:center;margin:20px 0;">'
                for img in product_images:
                    images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:200px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:0 10px;display:inline-block;"/>'
                images_html += '</div>'
            else:
                images_html = '<div style="text-align:center;margin:20px 0;">'
                for img in product_images:
                    images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:5px;display:inline-block;"/>'
                images_html += '</div>'
            self.logger.info(f"Generated non-clickable images_html with {len(product_images)} images for {campaign_type}")
        
        # Insert images after the reservation message
        # Look for the specific text pattern: "These items are reserved for you..."
        # Handle both <p>...</p> and <br> formatted HTML
        reservation_patterns = [
            r'(These items are reserved for you[^<]*(?:</p>|<br\s*/?>))',  # With </p> or <br>
            r'(reserved for you[^<]*(?:</p>|<br\s*/?>))',  # Shorter version
            r'(secure your selection[^<]*(?:</p>|<br\s*/?>))',  # Alternative ending
            r'(These items are reserved for you.*?)(?=<br\s*/?>)',  # Before next <br>
            r'(left something behind[^<]*(?:</p>|<br\s*/?>))',  # "Looks like you left something behind"
            r'(left a little something behind[^<]*(?:</p>|<br\s*/?>))',  # "Looks like you left a little something behind"
            r'(something behind[^<]*(?:</p>|<br\s*/?>))',  # Generic "something behind"
            r'(in your cart[^<]*(?:</p>|<br\s*/?>))',  # "You have items in your cart"
            r'(your cart[^<]*(?:</p>|<br\s*/?>))',  # Generic cart mention
        ]
        
        for pattern in reservation_patterns:
            match = re.search(pattern, html_content, re.IGNORECASE | re.DOTALL)
            if match:
                insert_pos = match.end()
                matched_text = match.group(0)[:50] if match.group(0) else ""
                self.logger.info(f"Inserting images after reservation pattern match: '{matched_text}...' at position {insert_pos}")
                return html_content[:insert_pos] + images_html + html_content[insert_pos:]
        
        # Fallback: Insert after first paragraph/line that mentions cart/items/products
        fallback_patterns = [
            r'(awaiting checkout[^<]*(?:</p>|<br\s*/?>))',
            r'(your cart[^<]*(?:</p>|<br\s*/?>))',
            r'(cart[^<]*(?:</p>|<br\s*/?>))',
            r'(items[^<]*(?:</p>|<br\s*/?>))',
            r'(products[^<]*(?:</p>|<br\s*/?>))',
        ]
        
        for pattern in fallback_patterns:
            match = re.search(pattern, html_content, re.IGNORECASE)
            if match:
                insert_pos = match.end()
                matched_text = match.group(0)[:50] if match.group(0) else ""
                self.logger.info(f"Inserting images after fallback pattern match: '{matched_text}...' at position {insert_pos}")
                return html_content[:insert_pos] + images_html + html_content[insert_pos:]
        
        # If no specific pattern found, insert after the greeting (first <p> or <h1> or line)
        greeting_patterns = [
            r'(<p[^>]*>\s*Dear[^<]*(?:</p>|<br\s*/?>))',
            r'(<p[^>]*>\s*Hi[^<]*(?:</p>|<br\s*/?>))',
            r'(<p[^>]*>\s*Hello[^<]*(?:</p>|<br\s*/?>))',
            r'(<p[^>]*>\s*Hey[^<]*(?:</p>|<br\s*/?>))',
            r'(<h1[^>]*>[^<]*(?:</p>|<br\s*/?>))',
            r'(Dear[^<]*(?:<br\s*/?>))',  # Plain text with <br>
            r'(Hi\s+[^<]+(?:<br\s*/?>))',  # Hi steven,<br>
            r'(Hello\s+[^<]+(?:<br\s*/?>))',  # Hello steven,<br>
        ]
        
        for pattern in greeting_patterns:
            match = re.search(pattern, html_content, re.IGNORECASE)
            if match:
                insert_pos = match.end()
                matched_text = match.group(0)[:50] if match.group(0) else ""
                self.logger.info(f"Inserting images after greeting pattern match: '{matched_text}...' at position {insert_pos}")
                return html_content[:insert_pos] + images_html + html_content[insert_pos:]
        
        # If no greeting found, insert after <body> tag
        body_match = re.search(r'(<body[^>]*>)', html_content, re.IGNORECASE)
        if body_match:
            insert_pos = body_match.end()
            self.logger.info(f"Inserting images after <body> tag at position {insert_pos}")
            return html_content[:insert_pos] + images_html + html_content[insert_pos:]
        
        # Last resort: prepend to content
        self.logger.warning("No insertion point found for images, prepending to content")
        return images_html + html_content
    
    async def _extract_email_subject(self, generated_content: str, campaign_type: str, variables: Dict) -> str:
        """Extract or generate email subject using brand-specific template"""
        brand_voice = variables.get('brand_tone')
        if not brand_voice:
            brand_voice = "friendly"

        # Try to get brand-specific template
        template = await self._get_content_template(campaign_type, brand_voice)

        if template and template.get('subject_tpl'):
            # Use template subject (no product image in subject)
            subject = self._fill_template(template['subject_tpl'], variables, add_product_image=False)
            # Sanitize any markdown from subject
            subject = sanitize_email_content(subject)
            return subject

        # Fallback to default subjects
        subjects = {
            "cart_abandonment": f"Don't forget about {variables.get('product_name')} in your cart!",
            "browse_abandonment": f"Your favorite {variables.get('product_name')} is still available",
            "post_purchase": f"Thank you for your purchase!",
            "re_engagement": f"We miss you at {variables.get('store_name')}",
            "checkout_abandonment": f"Your checkout is incomplete"
        }
        return subjects.get(campaign_type, "Important update from our store")
    
    async def _format_email_body(self, generated_content: str, campaign_type: str, variables: Dict) -> str:
        """Format the generated content as HTML email body using brand-specific template"""
        brand_voice = variables.get('brand_tone')
        if not brand_voice:
            brand_voice = "friendly"
        
        self.logger.info(f"_format_email_body called for campaign_type={campaign_type}, brand_voice={brand_voice}")
        self.logger.info(f"Variables has checkout_url: {bool(variables.get('checkout_url'))}")
        self.logger.info(f"Variables has product_images: {bool(variables.get('product_images'))}")
        
        # Try to get brand-specific template
        template = await self._get_content_template(campaign_type, brand_voice)
        
        if template and template.get('body_tpl'):
            self.logger.info(f"Using template body_tpl for {campaign_type}/{brand_voice}")
            # Add generated content to variables
            variables['ai_generated_body'] = generated_content
            
            # Generate product_images_section for campaigns that use template placeholder
            # cart_abandonment, checkout_abandonment, and post_purchase now use {product_images_section} placeholder
            if campaign_type in ["cart_abandonment", "checkout_abandonment", "post_purchase"]:
                product_images_section = self._generate_product_images_section(variables, campaign_type)
                variables['product_images_section'] = product_images_section
                self.logger.info(f"Generated product_images_section for {campaign_type}: {len(product_images_section)} chars")
            
            # For re_engagement, ensure new_arrivals_grid is populated
            if campaign_type == "re_engagement":
                if 'new_arrivals_grid' not in variables or not variables['new_arrivals_grid']:
                    from app.services.message_builders.new_arrivals_builder import NewArrivalsBuilder
                    store_id = variables.get('store_id', '')
                    if store_id:
                        new_arrivals_grid = await NewArrivalsBuilder.build_new_arrivals_grid(store_id, limit=2)
                    else:
                        new_arrivals_grid = NewArrivalsBuilder._build_fallback_grid()
                    variables['new_arrivals_grid'] = new_arrivals_grid
                self.logger.info(f"Re-engagement campaign: new_arrivals_grid length={len(variables.get('new_arrivals_grid', ''))}")
            
            # Fill template (product images will be inserted via placeholder)
            body = self._fill_template(template['body_tpl'], variables, add_product_image=False)
            self.logger.info(f"Template filled, body length: {len(body)}")
            # Convert to HTML
            html_body = self._convert_to_html(body)
            self.logger.info(f"Converted to HTML, length: {len(html_body)}")
            # Add product images to HTML only for campaigns that don't use template placeholder
            # cart_abandonment, checkout_abandonment, post_purchase, and re_engagement now use placeholder, so skip auto-insertion
            if campaign_type not in ["cart_abandonment", "checkout_abandonment", "post_purchase", "re_engagement"]:
                self.logger.info(f"About to call _add_product_images_to_html for {campaign_type}")
                html_body = self._add_product_images_to_html(html_body, variables, campaign_type)
                self.logger.info(f"After _add_product_images_to_html, length: {len(html_body)}")
            else:
                self.logger.info(f"Skipping _add_product_images_to_html for {campaign_type} - using template placeholder")
            
            # Add checkout button for cart abandonment if not already present
            checkout_url = variables.get("checkout_url", "")
            if campaign_type == "cart_abandonment" and checkout_url:
                # Check if button already exists in the HTML
                if 'Complete My Purchase' not in html_body and 'complete my purchase' not in html_body.lower():
                    self.logger.info(f"Adding checkout button for cart_abandonment campaign")
                    cta_text = "Complete My Purchase"
                    checkout_button_html = f'''
                    <div style="text-align:center;margin:30px 0;">
                        <a href="{checkout_url}" style="display:inline-block;padding:15px 40px;background-color:#007bff;color:#ffffff;text-decoration:none;border-radius:5px;font-weight:bold;font-size:16px;">{cta_text}</a>
                    </div>
                    '''
                    # Insert before closing body tag or at the end
                    if '</body>' in html_body:
                        html_body = html_body.replace('</body>', f'{checkout_button_html}</body>')
                    else:
                        html_body = html_body + checkout_button_html
                    self.logger.info(f"Checkout button added to email body")
            
            return html_body
        
        # Fallback to default format - build complete HTML with images and styled button
        import json
        
        # Build product images HTML
        product_images_html = ""
        product_images_str = variables.get("product_images", "[]")
        checkout_url = variables.get("checkout_url", "")
        
        try:
            product_images = json.loads(product_images_str) if product_images_str else []
        except:
            product_images = []
        
        # Build product images HTML based on campaign type
        if product_images:
            if campaign_type == "cart_abandonment" and checkout_url:
                # Cart abandonment: clickable images
                product_images_html = '<div style="text-align:center;margin:20px 0;">'
                for img in product_images:
                    product_images_html += f'<a href="{checkout_url}" style="display:inline-block;margin:5px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                product_images_html += '</div>'
            else:
                # Post-purchase or no checkout_url: display only
                product_images_html = '<div style="text-align:center;margin:20px 0;">'
                for img in product_images:
                    product_images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:5px;display:inline-block;"/>'
                product_images_html += '</div>'
        
        # Build styled checkout button with best-practice CTA text (only for cart_abandonment)
        checkout_button_html = ""
        if campaign_type == "cart_abandonment" and checkout_url:
            # Use action-oriented, personalized CTA text
            cta_text = "Complete My Purchase"  # Personal and action-driven
            checkout_button_html = f'''
            <div style="text-align:center;margin:30px 0;">
                <a href="{checkout_url}" style="display:inline-block;padding:15px 40px;background-color:#007bff;color:#ffffff;text-decoration:none;border-radius:5px;font-weight:bold;font-size:16px;">{cta_text}</a>
            </div>
            '''
        
        self.logger.info(f"Using fallback format for {campaign_type} (no template found)")

        # Build professional greeting with proper name handling
        customer_name = variables.get('customer_name', '').strip()
        if customer_name:
            greeting = f"Hello {customer_name},"
        else:
            greeting = "Hello,"

        # Build professional sign-off with store name
        store_name = variables.get('store_name', '').strip()
        if store_name:
            sign_off = f"Best regards,<br>{store_name} Team"
        else:
            sign_off = "Best regards,<br>The Team"

        # Clean up AI-generated content to remove duplicate greetings and sign-offs
        cleaned_content = generated_content if generated_content else ""

        # Sanitize markdown from AI-generated content
        original_content = cleaned_content
        cleaned_content = sanitize_email_content(cleaned_content)
        if original_content != cleaned_content:
            self.logger.info("Markdown sanitization applied to AI-generated content")

        # Remove common greetings that the AI might add
        greeting_patterns = [
            r'^\s*(?:Dear|Hello|Hi|Hey)\s+(?:Valued\s+Customer|Customer|there|friend)[,\s]*\s*',
            r'^\s*(?:Dear|Hello|Hi|Hey)\s+[^,\n]{1,50}[,\s]*\s*',  # Generic name greeting
        ]
        for pattern in greeting_patterns:
            cleaned_content = re.sub(pattern, '', cleaned_content, flags=re.IGNORECASE | re.MULTILINE)

        # Remove common sign-offs
        signoff_patterns = [
            r'\s*(?:Best\s+regards|Regards|Sincerely|Cheers|Thanks|Thank\s+you)[,\s]*\s*(?:\n|$).*$',
            r'\s*(?:The\s+Team|Customer\s+Service\s+Team|Support\s+Team)[,\s]*\s*(?:\n|$).*$',
        ]
        for pattern in signoff_patterns:
            cleaned_content = re.sub(pattern, '', cleaned_content, flags=re.IGNORECASE | re.MULTILINE)

        # Clean up extra whitespace
        cleaned_content = cleaned_content.strip()

        # Format the generated content with proper line breaks
        formatted_content = cleaned_content.replace('\n', '<br>') if cleaned_content else ""

        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Email</title>
        </head>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h1 style="color: #333; font-size: 24px; margin-bottom: 20px;">{greeting}</h1>
                {product_images_html}
                <div style="margin: 20px 0; font-size: 16px; color: #555;">
                    {formatted_content}
                </div>
                {checkout_button_html}
                <div style="margin-top: 30px; font-size: 14px; color: #777;">
                    <p>{sign_off}</p>
                </div>
            </div>
        </body>
        </html>
        """
    
    def _convert_to_html(self, text_content: str) -> str:
        """Convert plain text to HTML"""
        # Sanitize markdown first
        text_content = sanitize_email_content(text_content)
        # Convert newlines to <br> tags
        html = text_content.replace('\n', '<br>')
        # Wrap in HTML structure
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Email</title>
        </head>
        <body style="font-family: Arial, sans-serif; line-height: 1.6;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                {html}
            </div>
        </body>
        </html>
        """

    def _add_open_tracking_pixel(self, html_content: str, store_id: UUID, customer_id: UUID, message_id: UUID, campaign_type: str) -> str:
        """Add 1x1 tracking pixel to email HTML for open tracking"""
        try:
            from app.services.tracking_token_service import tracking_token_service
            from app.core.config import settings

            # Generate tracking token for open tracking
            tracking_token = tracking_token_service.generate_token(
                store_id=str(store_id),
                customer_id=str(customer_id),
                message_id=str(message_id),
                campaign_type=campaign_type,
                original_url="open_tracking"
            )

            base_url = settings.BASE_URL.rstrip('/')
            api_prefix = settings.API_V1_STR.rstrip('/')
            pixel_url = f"{base_url}{api_prefix}/open/{tracking_token}"
            pixel_html = f'<img src="{pixel_url}" width="1" height="1" alt="" style="display:block;" />'

            # Insert before closing body tag, or append if no body tag
            if '</body>' in html_content.lower():
                # Case-insensitive replace
                import re
                html_content = re.sub(r'</body>', f'{pixel_html}</body>', html_content, flags=re.IGNORECASE)
            else:
                html_content = html_content + pixel_html

            logger.info(f"Open tracking pixel added for message {message_id}")
        except Exception as e:
            logger.error(f"Failed to add open tracking pixel: {e}")
            # Return original content if tracking pixel fails

        return html_content

    async def _log_validation_failure(self, decision_id: str, validation_result: Dict):
        """Log validation failures for debugging and analytics"""
        # Log to database for analytics
        try:
            await self.db.create_validation_log({
                "decision_id": decision_id,
                "validation_result": validation_result,
                "created_at": datetime.now(timezone.utc)
            })
        except Exception as e:
            print(f"Failed to log validation failure: {str(e)}")
    
    async def get_customer_insights(self, customer_id: str, store_id: str) -> Dict[str, Any]:
        """Get comprehensive customer insights including state and eligibility"""
        
        # Get current journey state
        journey_state = await self.customer_state_manager.get_current_state(customer_id, store_id)
        
        # Get campaign eligibility
        eligibility = await self.customer_state_manager.get_campaign_eligibility(customer_id, store_id)
        
        # Get recent activity
        recent_events = await self._get_recent_customer_activity(customer_id, store_id)
        
        # Get fatigue status
        fatigue = await self._get_customer_fatigue_status(customer_id, store_id)
        
        return {
            "journey_state": journey_state,
            "campaign_eligibility": eligibility,
            "recent_activity": recent_events,
            "fatigue_status": fatigue,
            "last_updated": datetime.now(timezone.utc).isoformat()
        }
    
    async def _get_recent_customer_activity(self, customer_id: str, store_id: str, limit: int = 10) -> list:
        """Get recent customer events"""
        # Implementation would fetch recent events from database
        return []
    
    async def _get_customer_fatigue_status(self, customer_id: str, store_id: str) -> Dict:
        """Get customer fatigue status - computed from messages table"""
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import text
        from app.db import engine as _engine

        def _sync():
            with _engine.connect() as conn:
                now = datetime.now(timezone.utc)
                time_24h_ago = now - timedelta(hours=24)
                time_7d_ago = now - timedelta(days=7)

                result_24h = conn.execute(
                    text("""
                        SELECT COUNT(*) FROM messages
                        WHERE store_id = :store_id AND customer_id = :customer_id
                        AND sent_at >= :time_24h_ago
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id), "time_24h_ago": time_24h_ago}
                )
                messages_24h = result_24h.scalar() or 0

                result_7d = conn.execute(
                    text("""
                        SELECT COUNT(*) FROM messages
                        WHERE store_id = :store_id AND customer_id = :customer_id
                        AND sent_at >= :time_7d_ago
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id), "time_7d_ago": time_7d_ago}
                )
                messages_7d = result_7d.scalar() or 0

                result_last = conn.execute(
                    text("""
                        SELECT MAX(sent_at) FROM messages
                        WHERE store_id = :store_id AND customer_id = :customer_id
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id)}
                )
                last_sent_at = result_last.scalar()

                return {
                    "messages_24h": messages_24h,
                    "messages_7d": messages_7d,
                    "last_sent_at": last_sent_at.isoformat() if last_sent_at else None
                }

        return await asyncio.to_thread(_sync)
    
    async def execute_scheduled_campaign(
        self,
        decision_id: str,
        store_id: str,
        customer_id: str,
        campaign_type: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute a scheduled campaign that was previously delayed.
        
        This method is called by the campaign scheduler when a scheduled
        campaign's time has come (e.g., post-purchase follow-up 7 days later).
        
        Args:
            decision_id: The AI decision ID for this campaign
            store_id: Store UUID
            customer_id: Customer UUID
            campaign_type: Type of campaign (post_purchase, cart_abandonment, etc.)
            context: Context data including customer, store, and trigger event info
            
        Returns:
            Dict with execution result
        """
        logger.info(f"Executing scheduled campaign: {campaign_type} for customer {customer_id}")
        
        try:
            # Update the decision type from 'scheduled' to 'send' so it appears in activity feed
            from sqlalchemy import text
            from app.db import engine
            
            def _sync():
                with engine.begin() as conn:
                    original_reason_row = conn.execute(
                        text("SELECT decision_reason FROM ai_decisions WHERE id = :decision_id"),
                        {"decision_id": str(decision_id)}
                    ).fetchone()
                    original_reason = original_reason_row[0] if original_reason_row and original_reason_row[0] else ""
                    new_decision_reason = f"{original_reason}; Campaign executed" if original_reason else f"Scheduled {campaign_type} campaign executed"
                    conn.execute(
                        text("""
                            UPDATE ai_decisions
                            SET decision_type = 'send',
                                decision_reason = :decision_reason
                            WHERE id = :decision_id
                        """),
                        {
                            "decision_id": str(decision_id),
                            "decision_reason": new_decision_reason
                        }
                    )
                    return new_decision_reason
            preserved_reason = await asyncio.to_thread(_sync)
            
            decision = {
                "id": decision_id,
                "decision_type": "send",
                "campaign_type": campaign_type,
                "channel": "email",
                "decision_reason": preserved_reason
            }
            
            message_id = await self._execute_message(decision_id, context)

            if not message_id:
                return {
                    "success": False,
                    "decision_id": decision_id,
                    "campaign_type": campaign_type,
                    "customer_id": customer_id,
                    "error": "Message execution returned no message_id (missing email or redacted customer)"
                }

            return {
                "success": True,
                "decision_id": decision_id,
                "campaign_type": campaign_type,
                "customer_id": customer_id,
                "message_id": str(message_id),
                "executed_at": datetime.now(timezone.utc).isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to execute scheduled campaign {decision_id}: {e}", exc_info=True)
            return {
                "success": False,
                "decision_id": decision_id,
                "error": str(e)
            }

# Factory function for easy instantiation
def create_enhanced_ai_agent(db_service, ai_client=None): 
    """Factory function to create enhanced AI agent service"""
    # Import the global AI service if none is provided
    if ai_client is None:
        from app.services.ai_service import ai_service
        ai_client = ai_service
    return EnhancedAIAgentService(db_service, ai_client)


# Singleton instance for global access
from app.services.database_service import db_service
from app.services.ai_service import ai_service
enhanced_ai_agent_service = EnhancedAIAgentService(db_service, ai_service)