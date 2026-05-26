"""Reprocess the failed refund request"""
import asyncio
import sys
from uuid import UUID
from sqlalchemy.orm import Session
from app.db import engine
from app.models.billing import RefundRequest
from app.services.refund_service import RefundService

async def reprocess_refund(refund_id: str):
    print(f"=== Reprocessing Refund: {refund_id} ===")
    
    with Session(engine) as session:
        refund = session.query(RefundRequest).filter(
            RefundRequest.id == refund_id
        ).first()
        
        if not refund:
            print(f"Refund {refund_id} not found")
            return False
        
        print(f"Current Status: {refund.status}")
        print(f"Eligibility: {refund.eligibility_status}")
        print(f"Amount: ${refund.amount_requested}")
        print(f"Store ID: {refund.store_id}")
        print(f"Invoice ID: {refund.invoice_id}")
        
        if refund.status != "pending_review":
            print(f"Refund is not in pending_review status. Current status: {refund.status}")
            return False
        
        if refund.eligibility_status != "auto_eligible":
            print(f"Refund is not auto_eligible. Current eligibility: {refund.eligibility_status}")
            return False
        
        print("\nAttempting to reprocess...")
        
        try:
            # Reset status to allow reprocessing
            refund.status = "processing"
            session.commit()
            
            # Process the auto refund
            result = await RefundService.process_auto_refund(UUID(refund_id))
            
            if result:
                print("\n✓ Refund reprocessed successfully!")
                
                # Refresh to get updated data
                session.refresh(refund)
                print(f"New Status: {refund.status}")
                print(f"Shopify Credit ID: {refund.shopify_credit_id}")
                print(f"Processed At: {refund.processed_at}")
                return True
            else:
                print("\n✗ Refund reprocessing failed")
                session.refresh(refund)
                print(f"Status: {refund.status}")
                print(f"Admin Notes: {refund.admin_notes}")
                return False
                
        except Exception as e:
            print(f"\n✗ Error during reprocessing: {e}")
            import traceback
            traceback.print_exc()
            return False

if __name__ == "__main__":
    refund_id = "3a5da4c7-d5c2-4884-91d3-80c775eb3415"
    success = asyncio.run(reprocess_refund(refund_id))
    sys.exit(0 if success else 1)
