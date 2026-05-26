"""Admin API endpoints for IP ban and threat detection management.

These endpoints require admin API key authentication and provide
visibility and control over the IP ban system and threat detector.
"""

import time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import require_admin_api_key
from app.middleware.ip_ban_middleware import get_ban_store, BanRecord
from app.core.threat_detector import get_threat_detector

router = APIRouter()


class BanIPRequest(BaseModel):
    ip: str = Field(..., description="IP address to ban")
    reason: str = Field(..., description="Reason for the ban")
    ttl_seconds: Optional[int] = Field(86400, description="Time-to-live in seconds (null = permanent)")


class BanIPResponse(BaseModel):
    ip: str
    reason: str
    banned_at: str
    expires_at: Optional[str]
    threat_score: int
    violations: list[str]


class ThreatProfileResponse(BaseModel):
    ip: str
    total_score: int
    threat_level: str
    request_count: int
    threats_detected: list[dict]
    first_seen: str
    last_seen: str


class ThreatSummaryResponse(BaseModel):
    total_tracked_ips: int
    critical_threats: int
    high_threats: int
    medium_threats: int
    low_threats: int
    signatures_loaded: int


class BanListResponse(BaseModel):
    total_bans: int
    bans: list[dict]


@router.get("/bans", response_model=BanListResponse)
async def list_bans(
    admin: bool = Depends(require_admin_api_key),
):
    ban_store = get_ban_store()
    bans = ban_store.get_all_bans()
    return BanListResponse(
        total_bans=len(bans),
        bans=[
            {
                "ip": b.ip,
                "reason": b.reason,
                "banned_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(b.banned_at)),
                "expires_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(b.expires_at)) if b.expires_at else None,
                "threat_score": b.threat_score,
                "violations": b.violations[-10:],
            }
            for b in bans
        ],
    )


@router.post("/bans", response_model=BanIPResponse)
async def ban_ip(
    request: BanIPRequest,
    admin: bool = Depends(require_admin_api_key),
):
    ban_store = get_ban_store()
    record = ban_store.ban_ip(
        ip=request.ip,
        reason=request.reason,
        threat_score=0,
        ttl_seconds=request.ttl_seconds,
    )
    return BanIPResponse(
        ip=record.ip,
        reason=record.reason,
        banned_at=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(record.banned_at)),
        expires_at=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(record.expires_at)) if record.expires_at else None,
        threat_score=record.threat_score,
        violations=record.violations,
    )


@router.delete("/bans/{ip}")
async def unban_ip(
    ip: str,
    admin: bool = Depends(require_admin_api_key),
):
    ban_store = get_ban_store()
    success = ban_store.unban_ip(ip)
    if not success:
        raise HTTPException(status_code=404, detail=f"IP {ip} is not banned")
    return {"detail": f"IP {ip} has been unbanned"}


@router.get("/bans/{ip}")
async def get_ban_status(
    ip: str,
    admin: bool = Depends(require_admin_api_key),
):
    ban_store = get_ban_store()
    record = ban_store.get_ban_record(ip)
    if not record:
        return {"ip": ip, "banned": False}
    return {
        "ip": ip,
        "banned": True,
        "reason": record.reason,
        "banned_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(record.banned_at)),
        "expires_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(record.expires_at)) if record.expires_at else None,
        "threat_score": record.threat_score,
        "violations": record.violations[-10:],
    }


@router.get("/threats/summary", response_model=ThreatSummaryResponse)
async def get_threat_summary(
    admin: bool = Depends(require_admin_api_key),
):
    detector = get_threat_detector()
    summary = detector.get_threat_summary()
    return ThreatSummaryResponse(**summary)


@router.get("/threats/profiles")
async def list_threat_profiles(
    min_score: int = Query(0, description="Minimum threat score to include"),
    admin: bool = Depends(require_admin_api_key),
):
    detector = get_threat_detector()
    profiles = detector.get_all_threat_profiles(min_score=min_score)
    return {
        "total": len(profiles),
        "profiles": [
            {
                "ip": p.ip,
                "total_score": p.total_score,
                "threat_level": p.get_threat_level().value,
                "request_count": p.request_count,
                "threats_detected": p.threats_detected[-5:],
                "first_seen": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.first_seen)),
                "last_seen": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.last_seen)),
            }
            for p in sorted(profiles, key=lambda p: p.total_score, reverse=True)
        ],
    }


@router.get("/threats/profiles/{ip}")
async def get_threat_profile(
    ip: str,
    admin: bool = Depends(require_admin_api_key),
):
    detector = get_threat_detector()
    profile = detector.get_profile(ip)
    if not profile:
        return {"ip": ip, "tracked": False}
    return {
        "ip": ip,
        "tracked": True,
        "total_score": profile.total_score,
        "threat_level": profile.get_threat_level().value,
        "request_count": profile.request_count,
        "threats_detected": profile.threats_detected,
        "first_seen": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(profile.first_seen)),
        "last_seen": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(profile.last_seen)),
    }


@router.delete("/threats/profiles/{ip}")
async def reset_threat_profile(
    ip: str,
    admin: bool = Depends(require_admin_api_key),
):
    detector = get_threat_detector()
    success = detector.reset_profile(ip)
    if not success:
        return {"detail": f"No threat profile found for IP {ip}"}
    return {"detail": f"Threat profile for IP {ip} has been reset"}
