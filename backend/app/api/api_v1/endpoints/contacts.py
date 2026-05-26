from fastapi import APIRouter, HTTPException
from app.services.database_service import db_service
from app.models.lead import ContactCreate, ContactUpdate
from typing import List

router = APIRouter()

@router.get("/")
async def list_contacts(tenant_id: int):
    """List all contacts for a tenant"""
    try:
        contacts = db_service.list_contacts(tenant_id)
        return contacts
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{contact_id}")
async def get_contact(contact_id: int, tenant_id: int):
    """Get a specific contact by ID"""
    try:
        contact = db_service.get_contact(contact_id, tenant_id)
        if not contact:
            raise HTTPException(status_code=404, detail="Contact not found")
        return contact
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/")
async def create_contact(contact: ContactCreate):
    """Create a new contact"""
    try:
        contact_data = contact.dict()
        result = db_service.create_contact(contact_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/{contact_id}")
async def update_contact(contact_id: int, contact: ContactUpdate, tenant_id: int):
    """Update a contact"""
    try:
        contact_data = contact.dict(exclude_unset=True)
        
        # Handle potential metadata_json validation issues
        if 'metadata_json' in contact_data and contact_data['metadata_json'] is None:
            # Remove metadata_json if it's explicitly set to None to avoid DB issues
            del contact_data['metadata_json']
        
        result = db_service.update_contact(contact_id, tenant_id, contact_data)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{contact_id}")
async def delete_contact(contact_id: int, tenant_id: int):
    """Delete a contact"""
    try:
        result = db_service.delete_contact(contact_id, tenant_id)
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        return {"message": "Contact deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))