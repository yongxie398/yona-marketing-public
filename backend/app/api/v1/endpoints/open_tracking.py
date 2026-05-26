"""
Email Open Tracking API Endpoint

This module provides:
1. Open tracking pixel endpoint (/open/{token})
2. Updates messages.opened_at when email is opened
"""

from fastapi import APIRouter, Response
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.tracking_token_service import tracking_token_service
import logging

logger = logging.getLogger(__name__)

router = APIRouter(tags=["open-tracking"])

# 1x1 transparent GIF (43 bytes)
TRANSPARENT_GIF = bytes([
    0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0x01, 0x00, 0x01, 0x00,
    0x80, 0x00, 0x00, 0xff, 0xff, 0xff, 0x00, 0x00, 0x00, 0x2c,
    0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x02,
    0x02, 0x44, 0x01, 0x00, 0x3b
])


@router.get("/open/{tracking_token}")
async def track_email_open(tracking_token: str):
    """
    Track email open via tracking pixel.

    This endpoint:
    1. Validates the tracking token
    2. Updates messages.opened_at timestamp
    3. Returns a 1x1 transparent GIF

    Args:
        tracking_token: The tracking token from the email pixel

    Returns:
        1x1 transparent GIF image
    """
    try:
        payload = tracking_token_service.validate_token(tracking_token)
        if payload and payload.message_id:
            with Session(engine) as session:
                session.execute(
                    text("""
                        UPDATE messages
                        SET opened_at = COALESCE(opened_at, NOW()),
                            status = CASE WHEN status = 'clicked' THEN 'clicked' ELSE 'opened' END
                        WHERE id = :message_id
                        AND opened_at IS NULL
                    """),
                    {"message_id": payload.message_id}
                )
                session.commit()
                logger.info(f"Email open tracked for message {payload.message_id}")
    except Exception as e:
        logger.error(f"Failed to track email open: {e}")

    return Response(content=TRANSPARENT_GIF, media_type="image/gif")
