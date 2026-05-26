"""IP ban middleware for automatic blocking of malicious IPs.

This middleware provides fail2ban-style IP blocking that integrates with
the threat detector to automatically ban IPs exhibiting malicious behavior
such as repeated rate limit violations, sensitive file probes, and known
CVE endpoint scanning.
"""

import time
import json
import logging
from typing import Dict, Optional, Set, Tuple, List
from dataclasses import dataclass, field
from starlette.types import ASGIApp, Scope, Receive, Send
from starlette.responses import Response
from fastapi import Request

logger = logging.getLogger(__name__)


@dataclass
class BanRecord:
    ip: str
    reason: str
    banned_at: float
    expires_at: Optional[float]
    threat_score: int
    violations: List[str] = field(default_factory=list)


class IPBanStore:
    MAX_STORE_SIZE = 50000

    def __init__(self):
        self._bans: Dict[str, BanRecord] = {}
        self._violation_counts: Dict[str, Tuple[int, float]] = {}
        self._last_cleanup = time.time()
        self._cleanup_interval = 300

    def _cleanup(self):
        current_time = time.time()
        if current_time - self._last_cleanup < self._cleanup_interval:
            return

        expired_ips = [
            ip for ip, record in self._bans.items()
            if record.expires_at and current_time > record.expires_at
        ]
        for ip in expired_ips:
            del self._bans[ip]

        expired_violation_keys = [
            key for key, (_, ts) in self._violation_counts.items()
            if current_time - ts > 3600
        ]
        for key in expired_violation_keys:
            del self._violation_counts[key]

        while len(self._bans) > self.MAX_STORE_SIZE:
            oldest_ip = min(self._bans, key=lambda ip: self._bans[ip].banned_at)
            del self._bans[oldest_ip]

        self._last_cleanup = current_time
        if expired_ips or expired_violation_keys:
            logger.debug(
                f"IP ban store cleanup: removed {len(expired_ips)} expired bans, "
                f"{len(expired_violation_keys)} expired violation counts"
            )

    def is_banned(self, ip: str) -> bool:
        self._cleanup()
        record = self._bans.get(ip)
        if record is None:
            return False
        if record.expires_at and time.time() > record.expires_at:
            del self._bans[ip]
            return False
        return True

    def get_ban_record(self, ip: str) -> Optional[BanRecord]:
        self._cleanup()
        record = self._bans.get(ip)
        if record and record.expires_at and time.time() > record.expires_at:
            del self._bans[ip]
            return None
        return record

    def ban_ip(
        self,
        ip: str,
        reason: str,
        threat_score: int = 0,
        ttl_seconds: Optional[int] = 3600,
        violations: Optional[List[str]] = None,
    ) -> BanRecord:
        current_time = time.time()
        expires_at = current_time + ttl_seconds if ttl_seconds else None

        existing = self._bans.get(ip)
        if existing:
            existing.reason = reason
            existing.threat_score = max(existing.threat_score, threat_score)
            if expires_at:
                existing.expires_at = expires_at
            elif existing.expires_at and ttl_seconds:
                existing.expires_at = current_time + ttl_seconds
            if violations:
                existing.violations.extend(violations)
            return existing

        record = BanRecord(
            ip=ip,
            reason=reason,
            banned_at=current_time,
            expires_at=expires_at,
            threat_score=threat_score,
            violations=violations or [],
        )
        self._bans[ip] = record
        logger.warning(
            f"IP banned: {ip} - Reason: {reason}, "
            f"Threat score: {threat_score}, "
            f"TTL: {ttl_seconds}s, "
            f"Expires: {'never' if expires_at is None else time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(expires_at))}"
        )
        return record

    def unban_ip(self, ip: str) -> bool:
        if ip in self._bans:
            del self._bans[ip]
            logger.info(f"IP unbanned: {ip}")
            return True
        return False

    def record_violation(self, ip: str, violation_type: str, window_seconds: int = 3600) -> int:
        self._cleanup()
        current_time = time.time()
        key = f"{ip}:{violation_type}"

        if key in self._violation_counts:
            count, _ = self._violation_counts[key]
            self._violation_counts[key] = (count + 1, current_time)
            return count + 1
        else:
            self._violation_counts[key] = (1, current_time)
            return 1

    def get_violation_count(self, ip: str, violation_type: str) -> int:
        key = f"{ip}:{violation_type}"
        if key in self._violation_counts:
            count, ts = self._violation_counts[key]
            if time.time() - ts > 3600:
                del self._violation_counts[key]
                return 0
            return count
        return 0

    def get_all_bans(self) -> List[BanRecord]:
        self._cleanup()
        return list(self._bans.values())

    def get_ban_count(self) -> int:
        self._cleanup()
        return len(self._bans)


class IPBanMiddleware:
    """Pure ASGI middleware to block requests from banned IPs and detect threats.

    Integrates with the threat detector to automatically ban IPs
    that exhibit malicious behavior patterns. This middleware should be
    registered last (executes first) so banned IPs are blocked before
    any other processing occurs.
    """

    AUTO_BAN_THRESHOLDS = {
        "sensitive_path": {"max_violations": 2, "ttl_seconds": 86400},
        "cve_probe": {"max_violations": 1, "ttl_seconds": 86400 * 7},
        "user_enumeration": {"max_violations": 2, "ttl_seconds": 86400},
        "wordpress_scan": {"max_violations": 5, "ttl_seconds": 3600},
        "directory_traversal": {"max_violations": 2, "ttl_seconds": 86400},
        "credential_harvesting": {"max_violations": 1, "ttl_seconds": 86400 * 7},
        "backup_file_probe": {"max_violations": 3, "ttl_seconds": 86400},
        "database_dump_probe": {"max_violations": 1, "ttl_seconds": 86400 * 7},
    }

    INSTANT_BAN_TYPES = {
        "cve_probe",
        "database_dump_probe",
        "credential_harvesting",
    }

    def __init__(
        self,
        app: ASGIApp,
        ban_store: Optional[IPBanStore] = None,
        exempt_paths: Optional[list] = None,
        auto_ban_enabled: bool = True,
    ):
        self.app = app
        self.ban_store = ban_store or IPBanStore()
        self.exempt_paths = exempt_paths or [
            "/health",
            "/api/v1/health",
            "/api/v1/system/health",
        ]
        self.auto_ban_enabled = auto_ban_enabled
        self._threat_detector = None

    def _get_threat_detector(self):
        if self._threat_detector is None:
            try:
                from app.core.threat_detector import get_threat_detector
                self._threat_detector = get_threat_detector()
            except Exception as e:
                logger.warning(f"Failed to initialize threat detector: {e}")
        return self._threat_detector

    def _get_client_ip(self, scope: Scope) -> str:
        headers = dict(scope.get("headers", []))
        forwarded_for = headers.get(b"x-forwarded-for")
        if forwarded_for:
            return forwarded_for.decode().split(",")[0].strip()

        real_ip = headers.get(b"x-real-ip")
        if real_ip:
            return real_ip.decode()

        client = scope.get("client")
        if client:
            return client[0]

        return "unknown"

    def _process_threat(self, ip: str, path: str, method: str) -> Optional[dict]:
        if not self.auto_ban_enabled:
            return None

        detector = self._get_threat_detector()
        if detector is None:
            return None

        result = detector.analyze_request(ip, path, method)
        if result is None:
            return None

        primary_threat = result.get("primary_threat", {})
        threat_type = primary_threat.get("type", "unknown")
        threat_score = primary_threat.get("score", 0)

        if threat_type in self.INSTANT_BAN_TYPES:
            self.ban_store.ban_ip(
                ip=ip,
                reason=f"Instant ban: {threat_type} detected on {path}",
                threat_score=result.get("total_score", threat_score),
                ttl_seconds=self.AUTO_BAN_THRESHOLDS.get(threat_type, {}).get("ttl_seconds", 86400),
                violations=[f"{threat_type}:{path}"],
            )
            return result

        threshold = self.AUTO_BAN_THRESHOLDS.get(threat_type)
        if threshold:
            count = self.ban_store.record_violation(ip, threat_type)
            if count >= threshold["max_violations"]:
                self.ban_store.ban_ip(
                    ip=ip,
                    reason=f"Auto-banned: {threat_type} violations ({count} in window)",
                    threat_score=result.get("total_score", threat_score),
                    ttl_seconds=threshold["ttl_seconds"],
                    violations=[f"{threat_type}:{path}"],
                )

        return result

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        if any(path.startswith(exempt) for exempt in self.exempt_paths):
            await self.app(scope, receive, send)
            return

        client_ip = self._get_client_ip(scope)

        if self.ban_store.is_banned(client_ip):
            record = self.ban_store.get_ban_record(client_ip)
            logger.info(
                f"Blocked request from banned IP: {client_ip} - "
                f"Path: {path} - Reason: {record.reason if record else 'unknown'}"
            )
            response = Response(
                content=json.dumps({
                    "detail": "Access denied",
                    "message": "Your IP address has been blocked due to suspicious activity.",
                }),
                status_code=403,
                media_type="application/json",
            )
            await response(scope, receive, send)
            return

        method = scope.get("method", "GET")
        threat_result = self._process_threat(client_ip, path, method)

        if threat_result and self.ban_store.is_banned(client_ip):
            logger.info(
                f"Newly banned IP blocked: {client_ip} - "
                f"Path: {path} - Threat level: {threat_result.get('threat_level', 'unknown')}"
            )
            response = Response(
                content=json.dumps({
                    "detail": "Access denied",
                    "message": "Your IP address has been blocked due to suspicious activity.",
                }),
                status_code=403,
                media_type="application/json",
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


_ban_store: Optional[IPBanStore] = None


def get_ban_store() -> IPBanStore:
    global _ban_store
    if _ban_store is None:
        _ban_store = IPBanStore()
        logger.info("IP ban store initialized")
    return _ban_store
