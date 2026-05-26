# MVP AI Semantic Fields Implementation Guide

## Quick Start Implementation (MVP Focus)

Based on the SaaS patterns and your requirements, here's a streamlined implementation for the MVP.

## 1. Core AI Fields to Implement (MVP Set)

Following your guidance, start with these essential AI semantic fields:

✅ **Must Have for MVP:**
- `ai_subject` - Email subject lines
- `ai_product_pitch` - Product descriptions
- `ai_reengagement_message` - Customer reactivation copy
- `ai_urgency_line` - Time-sensitive messaging

⏳ **Post-MVP:**
- `ai_recommended_products` - Cross-sell recommendations
- `ai_cart_summary` - Cart abandonment summaries
- `ai_order_summary` - Order confirmations
- `ai_review_prompt` - Review requests

## 2. Simplified Implementation

### Backend Service (Minimal Viable)

```python
# backend/app/services/simple_ai_service.py
import openai
import json
from typing import Dict, Any

class SimpleAIService:
    def __init__(self):
        self.client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = "gpt-3.5-turbo"  # Cost-effective for MVP
    
    async def generate_mvp_fields(self, context: Dict[str, Any]) -> Dict[str, str]:
        """
        Generate essential AI fields for MVP
        Single prompt for all required fields
        """
        
        # Build minimal prompt
        prompt = self._build_mvp_prompt(context)
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self._get_mvp_system_prompt(context)},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=400
            )
            
            # Parse response
            content = response.choices[0].message.content
            ai_fields = self._parse_ai_response(content)
            
            return ai_fields
            
        except Exception as e:
            # Fallback content
            return self._get_fallback_fields(context)
    
    def _build_mvp_prompt(self, context: Dict) -> str:
        """Simple prompt for MVP fields"""
        
        customer_name = context.get('customer', {}).get('first_name', 'customer')
        campaign_type = context.get('campaign_type', 'general')
        
        base_prompt = f"""
Customer: {customer_name}
Campaign Type: {campaign_type}
        """
        
        # Add product context if available
        if context.get('product'):
            product = context['product']
            base_prompt += f"\nProduct: {product.get('title', 'product')} (${product.get('price', '0.00')})"
        
        # Add cart context if available
        if context.get('cart'):
            items = context['cart'].get('items', [])
            base_prompt += f"\nCart Items: {len(items)} items"
        
        base_prompt += """
        
Generate exactly 4 lines:
1. SUBJECT: [compelling email subject under 78 characters]
2. PITCH: [product pitch or re-engagement message]
3. URGENCY: [time-sensitive call to action]
4. CTATYPE: [browse/cart/reengage - for internal tracking]

Example format:
SUBJECT: Don't forget your items, Sarah!
PITCH: Your cart is still waiting with that premium leather wallet.
URGENCY: Complete checkout in 24 hours before sale ends!
CTATYPE: cart
        """
        
        return base_prompt
    
    def _get_mvp_system_prompt(self, context: Dict) -> str:
        """Simple system prompt for MVP"""
        
        campaign_type = context.get('campaign_type', 'general')
        
        prompts = {
            'abandoned_cart': "You create compelling cart recovery messages. Be urgent but friendly. Focus on FOMO and value.",
            'browse_abandonment': "You create engaging product browse recovery messages. Highlight benefits and create desire.",
            're_engagement': "You create warm customer re-engagement messages. Be empathetic and value-focused.",
            'post_purchase': "You create helpful post-purchase follow-ups. Be supportive and suggest next steps."
        }
        
        return prompts.get(campaign_type, "You create effective marketing messages.")
    
    def _parse_ai_response(self, response_text: str) -> Dict[str, str]:
        """Parse AI response into structured fields"""
        
        lines = response_text.strip().split('\n')
        fields = {}
        
        for line in lines:
            if line.startswith('SUBJECT:'):
                fields['ai_subject'] = line.replace('SUBJECT:', '').strip()[:78]
            elif line.startswith('PITCH:'):
                fields['ai_product_pitch'] = line.replace('PITCH:', '').strip()[:300]
                fields['ai_reengagement_message'] = fields['ai_product_pitch']  # Same content for MVP
            elif line.startswith('URGENCY:'):
                fields['ai_urgency_line'] = line.replace('URGENCY:', '').strip()[:150]
        
        return fields
    
    def _get_fallback_fields(self, context: Dict) -> Dict[str, str]:
        """Simple fallback content"""
        
        customer_name = context.get('customer', {}).get('first_name', 'friend')
        campaign_type = context.get('campaign_type', 'general')
        
        fallbacks = {
            'abandoned_cart': {
                'ai_subject': f"Complete your purchase, {customer_name}!",
                'ai_product_pitch': "Your selected items are waiting for you.",
                'ai_urgency_line': "Finish checkout before items sell out!"
            },
            'browse_abandonment': {
                'ai_subject': f"Still interested, {customer_name}?",
                'ai_product_pitch': "This product is perfect for your needs.",
                'ai_urgency_line': "Limited stock available - check it out!"
            },
            're_engagement': {
                'ai_subject': f"We've missed you, {customer_name}!",
                'ai_product_pitch': "We'd love to see you again at our store.",
                'ai_urgency_line': "Special offer waiting just for you!"
            }
        }
        
        return fallbacks.get(campaign_type, {
            'ai_subject': f"Hello {customer_name}!",
            'ai_product_pitch': "Check out what we have to offer.",
            'ai_urgency_line': "Don't wait too long!"
        })

# Usage example
async def send_ai_personalized_email(template_id: int, customer_id: int, data: Dict):
    """Simple MVP implementation"""
    
    # Get basic context
    customer = await db.get_customer(customer_id)
    context = {
        'customer': customer,
        'campaign_type': data.get('campaign_type', 'general'),
        'product': data.get('product'),
        'cart': data.get('cart')
    }
    
    # Generate AI content
    ai_service = SimpleAIService()
    ai_fields = await ai_service.generate_mvp_fields(context)
    
    # Render and send
    rendered_message = render_template(template_id, ai_fields)
    await send_email(customer['email'], ai_fields['ai_subject'], rendered_message)
```

## 3. Database Integration (Minimal)

```sql
-- Simple tables for MVP
CREATE TABLE IF NOT EXISTS ai_logs (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    campaign_type VARCHAR(50),
    fields_generated JSONB,
    success BOOLEAN,
    error TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Simple tenant AI config
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS brand_voice JSONB DEFAULT '{
    "tone": "friendly",
    "style": "concise"
}';
```

## 4. Template Integration

```html
<!-- Simple template with AI placeholders -->
<h1>{{ai_subject}}</h1>

<p>Hi {{customer_first_name}},</p>

<p>{{ai_product_pitch}}</p>

<p><strong>{{ai_urgency_line}}</strong></p>

<p>
  <a href="{{checkout_url}}">Complete your purchase</a>
</p>

<!-- Fallback handling -->
{% if not ai_subject %}
  <h1>Don't forget your items!</h1>
{% endif %}
```

## 5. Monitoring (Basic)

```python
# Simple logging for MVP
import logging

logger = logging.getLogger(__name__)

async def log_ai_attempt(customer_id: int, campaign_type: str, success: bool, error: str = None):
    """Basic AI logging"""
    await db.execute("""
        INSERT INTO ai_logs (customer_id, campaign_type, success, error) 
        VALUES ($1, $2, $3, $4)
    """, customer_id, campaign_type, success, error)
    
    if success:
        logger.info(f"AI success for customer {customer_id}")
    else:
        logger.error(f"AI failed for customer {customer_id}: {error}")
```

## 6. Deployment Checklist

### MVP Implementation Steps:
1. [ ] Add OpenAI API key to environment
2. [ ] Create simple AI service class
3. [ ] Add basic database logging table
4. [ ] Update templates with AI placeholders
5. [ ] Implement fallback content
6. [ ] Add basic monitoring
7. [ ] Test with sample data

### Quick Testing:
```bash
# Test AI generation
curl -X POST /api/test/ai-generation \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": 1,
    "campaign_type": "abandoned_cart",
    "product": {"title": "Test Product", "price": "29.99"}
  }'
```

This MVP approach gives you working AI personalization with minimal complexity while following the production patterns you described. You can expand to the full implementation as you validate the business value.