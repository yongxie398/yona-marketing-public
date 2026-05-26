from fastapi import APIRouter, Depends, HTTPException
from app.services.auth_service import AuthService
from app.services.database_service import db_service
from app.models.user import UserUpdate, UserResponse
from app.api.deps import get_current_user, require_admin_user

router = APIRouter()

@router.get("/me", response_model=UserResponse)
def get_current_user_profile(current_user: dict = Depends(get_current_user)):
    """
    Get current user profile (me endpoint).
    
    Authentication: JWT required (admin/internal users only)
    """
    try:
        # Remove hashed_password from response
        current_user.pop("hashed_password", None)
        return current_user
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))