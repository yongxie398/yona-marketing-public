# AI Semantic Field Generation Implementation

## Core Architecture for AI-Generated Placeholders

Following the SaaS pattern where AI semantic fields are generated just-in-time rather than stored, here's the implementation approach.

## 1. AI Semantic Field Definitions

### Contract Specifications

```python
# backend/app/models/ai_semantic_fields.py
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class AIProductRecommendation(BaseModel):
    title: str
    reason: str
    price: str
    product_url: Optional[str] = None

class AISemanticFields(BaseModel):
    # Email subject line
    ai_subject: str = Field(
        ..., 
        max_length=78,  # Klaviyo standard
        description="Compelling email subject line for high open rates"
    )
    
    # Cart abandonment content
    ai_cart_summary: Optional[str] = Field(
        None,
        max_length=200,
        description="Brief summary of cart contents with persuasion"
    )
    
    # Product pitch content
    ai_product_pitch: Optional[str] = Field(
        None,
        max_length=300,
        description="Persuasive product description highlighting benefits"
    )
    
    # Recommended products for cross-sell
    ai_recommended_products: Optional[List[AIProductRecommendation]] = Field(
        None,
        description="Structured product recommendations with reasoning"
    )
    
    # Customer re-engagement messaging
    ai_reengagement_message: Optional[str] = Field(
        None,
        max_length=250,
        description="Emotional reactivation copy for inactive customers"
    )
    
    # Urgency/time pressure messaging
    ai_urgency_line: Optional[str] = Field(
        None,
        max_length=150,
        description="Time-sensitive urgency messaging"
    )
    
    # Order summary for confirmation emails
    ai_order_summary: Optional[str] = Field(
        None,
        max_length=200,
        description="Narrative summary of order details"
    )
    
    # Review request copy
    ai_review_prompt: Optional[str] = Field(
        None,
        max_length=150,
        description="Friendly review request messaging"
    )
```

## 2. AI Core Service Implementation

```python
# backend/app/services/ai_core_service.py
import json
from typing import Dict, Any, Optional
from openai import OpenAI
from datetime import datetime
import asyncio

class AICoreService:
    def __init__(self, openai_client: OpenAI, database_service):
        self.client = openai_client
        self.db = database_service
        self.model = "gpt-4-turbo-preview"  # Production model
    
    async def generate_semantic_fields(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate all AI semantic fields in one structured call
        Following SaaS best practice of batch generation
        Uses existing prompt_templates table with campaign_type field
        """
        # Get appropriate AI prompt template
        prompt_template = await self._get_ai_prompt_template(context.get('campaign_type', 'general'))
        
        if not prompt_template:
            return self._generate_fallback_fields(context)
        
        # Build prompt using existing template structure
        prompt = self._build_prompt_from_template(prompt_template, context)
        
        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": prompt_template.system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.7,
                    max_tokens=800,
                    response_format={"type": "json_object"}
                )
            )
            
            ai_output = json.loads(response.choices[0].message.content)
            return self._validate_and_clean_output(ai_output, context)
            
        except Exception as e:
            # Fallback generation for reliability
            return self._generate_fallback_fields(context, str(e))
    
    async def _get_ai_prompt_template(self, campaign_type: str):
        """Get AI prompt template from existing prompt_templates table"""
        # Query existing prompt_templates table for AI-enabled templates
        templates = await self.db.get_prompt_templates_by_campaign(campaign_type)
        
        # Return first AI-enabled template for this campaign type
        for template in templates:
            if template.get('ai_enabled', False) and template.get('campaign_type') == campaign_type:
                return template
        
        return None
    
    def _build_prompt_from_template(self, template: Dict, context: Dict) -> str:
        """Build prompt using existing template variables"""
        prompt = template['user_template']
        
        # Replace template variables with actual context
        variables = template.get('variables', [])
        if isinstance(variables, str):
            variables = json.loads(variables)
        
        for var_name in variables:
            if var_name in context:
                value = str(context[var_name])
                prompt = prompt.replace(f'{{{{{var_name}}}}}', value)
        
        return prompt
    
    def _validate_and_clean_output(self, ai_output: Dict, context: Dict) -> Dict:
        """Validate and clean AI generated content"""
        validated = {}
        
        # Validate subject line
        if 'ai_subject' in ai_output:
            subject = ai_output['ai_subject'].strip()
            validated['ai_subject'] = subject[:78]  # Klaviyo limit
        
        # Validate cart summary
        if 'ai_cart_summary' in ai_output:
            summary = ai_output['ai_cart_summary'].strip()
            validated['ai_cart_summary'] = summary[:200]
        
        # Validate product pitch
        if 'ai_product_pitch' in ai_output:
            pitch = ai_output['ai_product_pitch'].strip()
            validated['ai_product_pitch'] = pitch[:300]
        
        # Validate re-engagement message
        if 'ai_reengagement_message' in ai_output:
            message = ai_output['ai_reengagement_message'].strip()
            validated['ai_reengagement_message'] = message[:250]
        
        # Validate urgency line
        if 'ai_urgency_line' in ai_output:
            urgency = ai_output['ai_urgency_line'].strip()
            validated['ai_urgency_line'] = urgency[:150]
        
        # Validate order summary
        if 'ai_order_summary' in ai_output:
            summary = ai_output['ai_order_summary'].strip()
            validated['ai_order_summary'] = summary[:200]
        
        # Validate review prompt
        if 'ai_review_prompt' in ai_output:
            prompt = ai_output['ai_review_prompt'].strip()
            validated['ai_review_prompt'] = prompt[:150]
        
        # Validate product recommendations
        if 'ai_recommended_products' in ai_output:
            recommendations = ai_output['ai_recommended_products']
            if isinstance(recommendations, list):
                cleaned_recs = []
                for rec in recommendations[:3]:  # Limit to 3 recommendations
                    if isinstance(rec, dict):
                        cleaned_rec = {
                            'title': str(rec.get('title', ''))[:100],
                            'reason': str(rec.get('reason', ''))[:200],
                            'price': str(rec.get('price', ''))[:20],
                            'product_url': str(rec.get('product_url', ''))[:200]
                        }
                        cleaned_recs.append(cleaned_rec)
                validated['ai_recommended_products'] = cleaned_recs
        
        return validated
    
    def _generate_fallback_fields(self, context: Dict, error: str = None) -> Dict:
        """Generate fallback content when AI fails"""
        campaign_type = context.get('campaign_type', 'general')
        customer_name = context.get('customer', {}).get('first_name', 'friend')
        product_name = context.get('product', {}).get('title', 'our products')
        
        fallbacks = {
            'abandoned_cart': {
                'ai_subject': f"Don't forget your items, {customer_name}!",
                'ai_cart_summary': f"You left {product_name} in your cart.",
                'ai_urgency_line': "Complete your purchase before items sell out!"
            },
            'browse_abandonment': {
                'ai_subject': f"Still interested in {product_name}?",
                'ai_product_pitch': f"Check out {product_name} - perfect for your needs!",
                'ai_urgency_line': "Limited stock available - don't miss out!"
            },
            're_engagement': {
                'ai_subject': f"We've missed you, {customer_name}!",
                'ai_reengagement_message': f"We'd love to see you again at our store.",
                'ai_urgency_line': "Special offer just for you - limited time!"
            },
            'post_purchase': {
                'ai_subject': f"Thanks for your order, {customer_name}!",
                'ai_order_summary': f"Your order of {product_name} is being prepared.",
                'ai_review_prompt': "How was your experience? We'd love your feedback!"
            }
        }
        
        return fallbacks.get(campaign_type, {
            'ai_subject': f"Hello {customer_name}!",
            'ai_urgency_line': "Don't wait too long!"
        })

# Usage example
async def generate_campaign_content(campaign_context: Dict) -> Dict:
    """Main function to generate AI content for campaigns"""
    
    ai_service = AICoreService(OpenAI(api_key=settings.OPENAI_API_KEY))
    
    # Generate all semantic fields at once
    semantic_fields = await ai_service.generate_semantic_fields(campaign_context)
    
    return semantic_fields
```

## 3. Context Assembly Service

```python
# backend/app/services/context_assembly_service.py
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

class ContextAssemblyService:
    def __init__(self, shopify_service, database_service):
        self.shopify_service = shopify_service
        self.db = database_service
    
    async def assemble_campaign_context(self, 
                                      campaign_type: str,
                                      customer_id: int,
                                      store_id: int,
                                      additional_data: Dict = None) -> Dict[str, Any]:
        """
        Assemble complete context for AI generation
        Following the principle: Raw data → Context → AI semantic fields
        """
        
        context = {
            'campaign_type': campaign_type,
            'timestamp': datetime.utcnow().isoformat()
        }
        
        # Get customer data
        customer = await self.db.get_customer(customer_id)
        if customer:
            context['customer'] = {
                'first_name': customer.get('first_name', ''),
                'last_name': customer.get('last_name', ''),
                'email': customer.get('email', ''),
                'total_spent': float(customer.get('total_spent', 0)),
                'orders_count': customer.get('orders_count', 0)
            }
        
        # Calculate behavioral metrics
        behavioral_data = await self._calculate_behavioral_metrics(customer_id)
        context.update(behavioral_data)
        
        # Get product/cart data if relevant
        if additional_data:
            if 'product_id' in additional_data:
                product = await self.shopify_service.get_product(additional_data['product_id'])
                context['product'] = product
            
            if 'cart_id' in additional_data:
                cart = await self.shopify_service.get_cart(additional_data['cart_id'])
                context['cart'] = cart
        
        # Get brand tone settings
        tenant_config = await self.db.get_tenant_config(store_id)
        context['brand_tone'] = {
            'tone': tenant_config.get('brand_tone', 'friendly'),
            'style': tenant_config.get('brand_style', 'concise'),
            'formality': tenant_config.get('brand_formality', 'professional')
        }
        
        # Add campaign-specific data
        if additional_data:
            context.update(additional_data)
        
        return context
    
    async def _calculate_behavioral_metrics(self, customer_id: int) -> Dict[str, Any]:
        """Calculate customer behavioral metrics"""
        metrics = {}
        
        # Days since last purchase
        last_order = await self.db.get_last_order_for_customer(customer_id)
        if last_order and last_order.get('created_at'):
            last_purchase_date = datetime.fromisoformat(last_order['created_at'].replace('Z', '+00:00'))
            days_since = (datetime.utcnow() - last_purchase_date).days
            metrics['days_since_last_purchase'] = days_since
        else:
            metrics['days_since_last_purchase'] = None
        
        # Order count (validated from our records)
        order_count = await self.db.get_customer_order_count(customer_id)
        metrics['order_count'] = order_count
        
        # Customer tier based on spending
        customer = await self.db.get_customer(customer_id)
        total_spent = float(customer.get('total_spent', 0)) if customer else 0
        if total_spent >= 1000:
            metrics['customer_tier'] = 'vip'
        elif total_spent >= 200:
            metrics['customer_tier'] = 'premium'
        else:
            metrics['customer_tier'] = 'standard'
        
        return metrics

# Usage example
async def prepare_ai_context(campaign_type: str, customer_id: int, store_id: int, data: Dict):
    """Prepare context for AI generation"""
    context_service = ContextAssemblyService(shopify_service, database_service)
    return await context_service.assemble_campaign_context(campaign_type, customer_id, store_id, data)
```

## 4. Template Integration

```python
# backend/app/services/template_rendering_service.py
import re
from typing import Dict, Any

class TemplateRenderingService:
    def __init__(self):
        self.ai_field_pattern = r'\{\{(ai_[a-zA-Z_]+)\}\}'
    
    def render_template_with_ai_fields(self, 
                                     template_body: str, 
                                     ai_fields: Dict[str, Any],
                                     fallback_content: Dict[str, str] = None) -> str:
        """
        Render template with AI-generated semantic fields
        Following the pattern: Template engine handles AI placeholders
        """
        
        result = template_body
        
        # Extract AI field placeholders
        ai_placeholders = re.findall(self.ai_field_pattern, result)
        
        # Replace AI fields with generated content
        for placeholder in ai_placeholders:
            if placeholder in ai_fields:
                content = ai_fields[placeholder]
                # Handle structured content (like product recommendations)
                if isinstance(content, list):
                    content = self._format_structured_content(placeholder, content)
                elif isinstance(content, dict):
                    content = str(content)  # Convert dict to string
                
                result = result.replace(f'{{{{{placeholder}}}}}', str(content))
            elif fallback_content and placeholder in fallback_content:
                # Use fallback content if AI failed
                result = result.replace(f'{{{{{placeholder}}}}}', fallback_content[placeholder])
            else:
                # Remove placeholder if no content available
                result = result.replace(f'{{{{{placeholder}}}}}', '[Content unavailable]')
        
        return result
    
    def _format_structured_content(self, field_name: str, content: list) -> str:
        """Format structured AI content appropriately"""
        
        if field_name == 'ai_recommended_products':
            formatted_items = []
            for item in content:
                formatted_items.append(
                    f"• {item['title']} - {item['reason']} ({item['price']})"
                )
            return '\n'.join(formatted_items)
        
        return str(content)  # Default formatting
    
    async def render_complete_message(self, 
                                    template_id: int,
                                    customer_id: int,
                                    context_data: Dict) -> Dict[str, str]:
        """
        Complete message rendering pipeline
        """
        
        # 1. Get template
        template = await self.db.get_template(template_id)
        
        # 2. Assemble context
        context = await prepare_ai_context(
            template.campaign_type,
            customer_id,
            template.store_id,
            context_data
        )
        
        # 3. Generate AI semantic fields
        ai_fields = await generate_campaign_content(context)
        
        # 4. Render template
        rendered_body = self.render_template_with_ai_fields(
            template.body,
            ai_fields,
            template.fallback_content
        )
        
        # 5. Handle subject line specially
        rendered_subject = ai_fields.get('ai_subject', 'Important message for you')
        
        return {
            'subject': rendered_subject,
            'body': rendered_body,
            'ai_fields_used': list(ai_fields.keys()),
            'generated_at': datetime.utcnow().isoformat()
        }

# Usage example
async def send_personalized_campaign(template_id: int, customer_id: int, data: Dict):
    """Send campaign with AI-generated personalization"""
    
    renderer = TemplateRenderingService()
    rendered_message = await renderer.render_complete_message(template_id, customer_id, data)
    
    # Send via email/SMS service
    await messaging_service.send_message(
        customer_id=customer_id,
        subject=rendered_message['subject'],
        body=rendered_message['body'],
        channel=data.get('channel', 'email')
    )
    
    # Log for analytics and compliance
    await self.db.log_message_generation(
        template_id=template_id,
        customer_id=customer_id,
        ai_fields=rendered_message['ai_fields_used'],
        timestamp=rendered_message['generated_at']
    )
```

## 5. Monitoring and Analytics

```python
# backend/app/services/ai_monitoring_service.py
from datetime import datetime
import logging

class AIMonitoringService:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def log_ai_generation(self, 
                              customer_id: int,
                              campaign_type: str,
                              ai_fields: Dict[str, Any],
                              success: bool,
                              error: str = None):
        """Log AI generation for monitoring and debugging"""
        
        log_entry = {
            'customer_id': customer_id,
            'campaign_type': campaign_type,
            'fields_generated': list(ai_fields.keys()),
            'success': success,
            'error': error,
            'timestamp': datetime.utcnow().isoformat()
        }
        
        # Store in database for analytics
        await self.db.insert_ai_log(log_entry)
        
        # Log for immediate monitoring
        if success:
            self.logger.info(f"AI generation successful for customer {customer_id}")
        else:
            self.logger.error(f"AI generation failed for customer {customer_id}: {error}")
    
    async def get_ai_performance_metrics(self, days: int = 30) -> Dict:
        """Get AI performance analytics"""
        
        metrics = await self.db.query_ai_metrics(days)
        
        return {
            'total_generations': metrics['total_count'],
            'success_rate': metrics['success_count'] / metrics['total_count'] if metrics['total_count'] > 0 else 0,
            'average_response_time': metrics['avg_response_time'],
            'most_common_errors': metrics['error_counts'],
            'field_success_rates': metrics['field_success_rates']
        }

# Integration with main flow
async def monitored_ai_generation(context: Dict) -> Dict:
    """AI generation with full monitoring"""
    
    monitor = AIMonitoringService()
    ai_service = AICoreService(OpenAI(api_key=settings.OPENAI_API_KEY))
    
    try:
        ai_fields = await ai_service.generate_semantic_fields(context)
        await monitor.log_ai_generation(
            customer_id=context.get('customer', {}).get('id'),
            campaign_type=context.get('campaign_type'),
            ai_fields=ai_fields,
            success=True
        )
        return ai_fields
        
    except Exception as e:
        await monitor.log_ai_generation(
            customer_id=context.get('customer', {}).get('id'),
            campaign_type=context.get('campaign_type'),
            ai_fields={},
            success=False,
            error=str(e)
        )
        # Return fallback content
        return ai_service._generate_fallback_fields(context)
```

This implementation follows the production-grade SaaS pattern where:

1. **AI semantic fields are generated just-in-time** (not stored)
2. **Batch generation** for efficiency 
3. **Clear separation of concerns** between data assembly, AI generation, and template rendering
4. **Robust fallback mechanisms** for reliability
5. **Comprehensive monitoring** for debugging and compliance

The architecture mirrors how Klaviyo, Omnisend, and other prominent SaaS platforms handle AI-generated content in their marketing automation systems.