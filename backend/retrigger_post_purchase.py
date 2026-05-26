"""
Script to retrigger post-purchase message generation for testing
"""

import asyncio
import sys
import json

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.enhanced_ai_agent import EnhancedAIAgentService
from app.services.database_service import DatabaseService
from app.services.ai_service import ai_service

async def retrigger_post_purchase(decision_id: str):
    """Retrigger post-purchase message generation"""
    
    print("=" * 80)
    print(f"Retriggering Post-Purchase for Decision: {decision_id}")
    print("=" * 80)
    
    db = DatabaseService()
    
    with Session(engine) as session:
        # Get the ai_context for this decision
        result = session.execute(
            text("""
                SELECT c.id, c.context_payload, c.store_id, c.customer_id
                FROM ai_contexts c
                JOIN ai_decisions d ON d.context_id = c.id
                WHERE d.id = :decision_id
            """),
            {"decision_id": str(decision_id)}
        )
        row = result.fetchone()
        
        if not row:
            print("❌ No context found!")
            return
        
        context_id = row[0]
        context_payload = row[1]
        store_id = row[2]
        customer_id = row[3]
        
        if isinstance(context_payload, str):
            try:
                context_payload = json.loads(context_payload)
            except:
                pass
        
        print("\n[1] Context Data:")
        print(f"  Context ID: {context_id}")
        print(f"  Store ID: {store_id}")
        print(f"  Customer ID: {customer_id}")
        
        # Build decision object
        decision = {
            "id": decision_id,
            "decision_type": "send",
            "campaign_type": "post_purchase",
            "channel": "email",
            "decision_reason": "Retriggered for testing"
        }
        
        print("\n[2] Retriggering message generation...")
        
        try:
            # Create the enhanced AI agent service
            agent = EnhancedAIAgentService(db, ai_service)
            
            # Generate message content
            content_result = await agent._generate_message_content(decision, context_payload)
            
            if content_result.get("success"):
                print("\n✅ Message content generated successfully!")
                print(f"  Subject: {content_result.get('email', {}).get('subject')}")
                
                # Check for recommendations in the body
                body = content_result.get('email', {}).get('body', '')
                
                if "recommendations_section_html" in body:
                    print("  Contains recommendations_section_html: Yes")
                if "Explore More" in body:
                    print("  Contains fallback 'Explore More': Yes (recommendations still not available)")
                if "product_images_section" in body:
                    print("  Contains product_images_section: Yes")
                
                # Count product cards in recommendations
                if '<td width="50%"' in body and 'product-card' in body:
                    print("  Product recommendation cards found: Yes")
                
                # Save the generated content to a file for inspection
                output_file = f"retriggered_email_{decision_id[:8]}.html"
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(body)
                print(f"\n  Email body saved to: {output_file}")
            else:
                print(f"\n❌ Failed to generate content: {content_result.get('error')}")
                
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 80)
    print("Retrigger Complete")
    print("=" * 80)

if __name__ == "__main__":
    decision_id = "b7e469af-7b94-4563-851f-e5d816c47cc2"
    asyncio.run(retrigger_post_purchase(decision_id))
