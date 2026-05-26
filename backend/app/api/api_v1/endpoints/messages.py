from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from app.services.messaging_service import messaging_service
from app.models.message import MessageCreate

router = APIRouter()

class EmailSendRequest(BaseModel):
    tenant_id: int
    lead_id: int
    to_email: str
    subject: str
    content: str
    cc_emails: Optional[str] = None
    bcc_emails: Optional[str] = None

class SMSSendRequest(BaseModel):
    tenant_id: int
    lead_id: int
    to_phone: str
    content: str

@router.get("/")
async def list_messages():
    return {"message": "List of messages"}

@router.get("/{message_id}")
async def get_message(message_id: int):
    return {"message": f"Get message {message_id}"}

@router.post("/send-email")
async def send_email(email_request: EmailSendRequest):
    """
    Send an email message
    """
    try:
        message_data = {
            "tenant_id": email_request.tenant_id,
            "lead_id": email_request.lead_id,
            "to_email": email_request.to_email,
            "subject": email_request.subject,
            "content": email_request.content,
            "cc_emails": email_request.cc_emails,
            "bcc_emails": email_request.bcc_emails
        }
        
        result = await messaging_service.send_email(message_data)
        
        if result["status"] == "success":
            return {
                "message": "Email sent successfully",
                "message_id": result["message_id"],
                "provider_message_id": result.get("provider_message_id")
            }
        else:
            raise HTTPException(status_code=500, detail=result["provider_response"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send email: {str(e)}")

@router.post("/send-sms")
async def send_sms(sms_request: SMSSendRequest):
    """
    Send an SMS message
    """
    try:
        message_data = {
            "tenant_id": sms_request.tenant_id,
            "lead_id": sms_request.lead_id,
            "to_phone": sms_request.to_phone,
            "content": sms_request.content
        }
        
        result = messaging_service.send_sms(message_data)
        
        if result["status"] == "success":
            return {
                "message": "SMS sent successfully",
                "message_id": result["message_id"],
                "provider_message_id": result.get("provider_message_id")
            }
        else:
            raise HTTPException(status_code=500, detail=result["provider_response"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send SMS: {str(e)}")


class SendTemplateMessageRequest(BaseModel):
    template_id: int
    audience_ids: List[int]  # List of lead IDs
    tenant_id: int


@router.post("/send-template-message")
async def send_template_message(request: SendTemplateMessageRequest):
    """
    Send a message using a template to multiple recipients
    """
    try:
        result = messaging_service.send_message_from_template(
            template_id=request.template_id,
            audience_ids=request.audience_ids,
            tenant_id=request.tenant_id
        )
        
        return {
            "message": f"Message sent successfully to {len(request.audience_ids)} recipients",
            "sent_count": len(request.audience_ids),
            "results": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send template message: {str(e)}")