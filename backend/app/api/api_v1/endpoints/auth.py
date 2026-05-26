from fastapi import HTTPException, Header, Request, APIRouter, Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from app.core.config import settings
from app.services.audit_service import audit_service, AuditAction
from typing import Optional
import secrets
import logging

logger = logging.getLogger(__name__)

# OAuth2 scheme for token authentication
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/auth/login",
    auto_error=False
)

router = APIRouter()


async def verify_api_key(
    request: Request,
    api_key: str = Header(None, alias="X-API-Key")
) -> bool:
    """Verify API key for external integrations (Shopify app) with audit logging"""
    client_ip = request.client.host if request.client else None

    if not api_key:
        # Log failed API key verification - missing key
        await audit_service.log_auth_event(
            action=AuditAction.API_KEY_MISSING,
            success=False,
            details={
                "endpoint": str(request.url),
                "method": request.method,
                "reason": "API key is required"
            },
            request=request
        )
        raise HTTPException(
            status_code=401,
            detail="API key is required",
            headers={"WWW-Authenticate": "X-API-Key"}
        )

    # Check if the provided API key matches the configured AI service API key
    if not secrets.compare_digest(api_key, settings.AI_SERVICE_API_KEY):
        # Log failed API key verification - invalid key
        await audit_service.log_auth_event(
            action=AuditAction.API_KEY_INVALID,
            success=False,
            details={
                "endpoint": str(request.url),
                "method": request.method,
                "reason": "Invalid API key provided",
                "key_prefix": api_key[:8] + "..." if len(api_key) > 8 else None
            },
            request=request
        )
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "X-API-Key"}
        )

    # Log successful API key verification
    await audit_service.log_auth_event(
        action="api_key_verification",
        success=True,
        details={
            "endpoint": str(request.url),
            "method": request.method,
            "auth_method": "api_key"
        },
        request=request
    )

    return True


@router.post("/login")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends()
):
    """
    Authenticate user and return access token with audit logging.
    """
    from app.services.auth_service import auth_service

    try:
        # Attempt authentication
        user = auth_service.authenticate_user(form_data.username, form_data.password)

        if not user:
            # Log failed login
            await audit_service.log_auth_event(
                action="login",
                user_id=form_data.username,
                success=False,
                details={
                    "reason": "Invalid credentials",
                    "auth_method": "password"
                },
                request=request
            )
            raise HTTPException(
                status_code=401,
                detail="Invalid username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Create access token
        from datetime import timedelta
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = auth_service.create_access_token(
            data={"sub": str(user.get("id")), "email": user.get("email")},
            expires_delta=access_token_expires
        )

        # Log successful login
        await audit_service.log_auth_event(
            action="login",
            user_id=user.get("id"),
            success=True,
            details={
                "auth_method": "password",
                "email": user.get("email"),
                "token_expires_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES
            },
            request=request
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        # Log system error
        await audit_service.log_auth_event(
            action="login",
            user_id=form_data.username,
            success=False,
            details={
                "reason": "System error",
                "error": str(e),
                "auth_method": "password"
            },
            request=request
        )
        raise HTTPException(
            status_code=500,
            detail="Authentication failed due to system error"
        )


@router.post("/logout")
async def logout(
    request: Request,
    token: str = Depends(oauth2_scheme)
):
    """
    Logout user with audit logging.
    Note: Token invalidation would require a token blacklist (Redis recommended).
    """
    from app.core.security import decode_access_token

    user_id = None
    try:
        if token:
            payload = decode_access_token(token)
            user_id = payload.get("sub")
    except Exception:
        pass

    # Log logout event
    await audit_service.log_auth_event(
        action="logout",
        user_id=user_id,
        success=True,
        details={
            "auth_method": "token",
            "note": "Client should discard token"
        },
        request=request
    )

    return {"message": "Successfully logged out"}


@router.post("/password-reset-request")
async def password_reset_request(
    request: Request,
    email: str
):
    """
    Request password reset with audit logging.
    """
    from app.services.database_service import db_service

    # Check if user exists (but don't reveal this information)
    user = db_service.get_user_by_email(email)

    # Always log the request (even if user not found for security)
    await audit_service.log_auth_event(
        action="password_reset_request",
        user_id=user.get("id") if user else None,
        success=True,
        details={
            "email": email,
            "user_exists": user is not None,
            "note": "Password reset email sent if user exists"
        },
        request=request
    )

    # In production, send actual reset email here
    return {
        "message": "If an account with this email exists, a password reset link has been sent"
    }


@router.post("/refresh-token")
async def refresh_token(
    request: Request,
    token: str = Depends(oauth2_scheme)
):
    """
    Refresh access token with audit logging.
    """
    from app.core.security import decode_access_token
    from app.services.auth_service import auth_service
    from datetime import timedelta

    if not token:
        await audit_service.log_auth_event(
            action="token_refresh",
            success=False,
            details={"reason": "No token provided"},
            request=request
        )
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"}
        )

    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        email = payload.get("email")

        # Create new token
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        new_token = auth_service.create_access_token(
            data={"sub": user_id, "email": email},
            expires_delta=access_token_expires
        )

        # Log successful token refresh
        await audit_service.log_auth_event(
            action="token_refresh",
            user_id=user_id,
            success=True,
            details={
                "auth_method": "token",
                "token_expires_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES
            },
            request=request
        )

        return {
            "access_token": new_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        }

    except Exception as e:
        await audit_service.log_auth_event(
            action="token_refresh",
            success=False,
            details={"reason": "Invalid token", "error": str(e)},
            request=request
        )
        raise HTTPException(
            status_code=401,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"}
        )