"""Threat detection module for identifying malicious request patterns.

This module monitors incoming requests for known attack signatures including
sensitive file probes, CVE endpoint scans, user enumeration, and other
reconnaissance activities. It assigns threat scores to IPs and integrates
with the IP ban middleware for automatic blocking.
"""

import time
import re
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class ThreatLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ThreatType(Enum):
    SENSITIVE_FILE_PROBE = "sensitive_path"
    CVE_ENDPOINT_SCAN = "cve_probe"
    USER_ENUMERATION = "user_enumeration"
    DIRECTORY_TRAVERSAL = "directory_traversal"
    CREDENTIAL_HARVESTING = "credential_harvesting"
    WORDPRESS_SCAN = "wordpress_scan"
    BACKUP_FILE_PROBE = "backup_file_probe"
    DATABASE_DUMP_PROBE = "database_dump_probe"


@dataclass
class ThreatSignature:
    name: str
    pattern: re.Pattern
    threat_type: ThreatType
    threat_level: ThreatLevel
    score: int
    description: str


@dataclass
class IPThreatProfile:
    ip: str
    total_score: int = 0
    threats_detected: List[dict] = field(default_factory=list)
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    request_count: int = 0

    def add_threat(self, threat: dict):
        self.total_score += threat.get("score", 0)
        self.threats_detected.append(threat)
        self.last_seen = time.time()

    def get_threat_level(self) -> ThreatLevel:
        if self.total_score >= 50:
            return ThreatLevel.CRITICAL
        elif self.total_score >= 25:
            return ThreatLevel.HIGH
        elif self.total_score >= 10:
            return ThreatLevel.MEDIUM
        return ThreatLevel.LOW


SENSITIVE_FILE_PATTERNS = [
    r"\.env$",
    r"\.env\.",
    r"\.env\.bak$",
    r"\.env\.local$",
    r"\.env\.production$",
    r"\.env\.staging$",
    r"\.git/HEAD$",
    r"\.git/config$",
    r"\.htaccess$",
    r"\.htpasswd$",
    r"config\.(php|py|rb|yml|yaml|json|ini)$",
    r"settings\.(py|php|yml|yaml|json)$",
    r"database\.(yml|yaml|json)$",
    r"credentials\.(json|yml|yaml|xml)$",
    r"secrets\.(yml|yaml|json|xml)$",
    r"id_rsa$",
    r"id_ed25519$",
    r"\.ssh/",
    r"wp_mail_smtp\.ini$",
]

BACKUP_FILE_PATTERNS = [
    r"\.bak$",
    r"\.backup$",
    r"\.old$",
    r"\.new$",
    r"\.orig$",
    r"\.save$",
    r"\.swp$",
    r"\.tmp$",
    r"\.copy$",
    r"~$",
]

WORDPRESS_PATTERNS = [
    r"wp-config\.php",
    r"wp-content/",
    r"wp-includes/",
    r"wp-admin/",
    r"wp-json/",
    r"wp-login\.php",
    r"wp-cron\.php",
]

CVE_PATTERNS = [
    (r"wp-json/gravitysmtp/v1/tests/mock-data", "CVE-2024-9507/CVE-2025-1430"),
    (r"wp-json/wp/v2/users", "WordPress User Enumeration"),
    (r"xmlrpc\.php", "WordPress XML-RPC"),
    (r"wp-json/wp/v2/posts", "WordPress REST API Post Enumeration"),
]

DATABASE_DUMP_PATTERNS = [
    r"mysql\.sql$",
    r"dump\.sql$",
    r"database\.sql$",
    r"backup\.sql$",
    r"db\.sql$",
    r"\.sql\.gz$",
    r"\.sql\.bak$",
    r"wp-content/mysql\.sql$",
    r"wp-content/backup",
]

DIRECTORY_TRAVERSAL_PATTERNS = [
    r"\.\./",
    r"\.\.\\",
    r"/workspaces/",
    r"/etc/passwd",
    r"/etc/shadow",
    r"/proc/self",
    r"\\windows\\",
    r"\\system32\\",
]


class ThreatDetector:
    MAX_PROFILES = 20000
    CLEANUP_INTERVAL = 300

    def __init__(self):
        self._profiles: Dict[str, IPThreatProfile] = {}
        self._signatures: List[ThreatSignature] = []
        self._last_cleanup = time.time()
        self._alert_callbacks = []
        self._compile_signatures()

    def _compile_signatures(self):
        for pattern in SENSITIVE_FILE_PATTERNS:
            try:
                self._signatures.append(ThreatSignature(
                    name=f"sensitive_file:{pattern}",
                    pattern=re.compile(pattern, re.IGNORECASE),
                    threat_type=ThreatType.SENSITIVE_FILE_PROBE,
                    threat_level=ThreatLevel.CRITICAL,
                    score=15,
                    description=f"Sensitive file probe: {pattern}",
                ))
            except re.error:
                pass

        for pattern in BACKUP_FILE_PATTERNS:
            try:
                self._signatures.append(ThreatSignature(
                    name=f"backup_file:{pattern}",
                    pattern=re.compile(pattern, re.IGNORECASE),
                    threat_type=ThreatType.BACKUP_FILE_PROBE,
                    threat_level=ThreatLevel.HIGH,
                    score=10,
                    description=f"Backup file probe: {pattern}",
                ))
            except re.error:
                pass

        for pattern in WORDPRESS_PATTERNS:
            try:
                self._signatures.append(ThreatSignature(
                    name=f"wordpress:{pattern}",
                    pattern=re.compile(pattern, re.IGNORECASE),
                    threat_type=ThreatType.WORDPRESS_SCAN,
                    threat_level=ThreatLevel.MEDIUM,
                    score=5,
                    description=f"WordPress scan: {pattern}",
                ))
            except re.error:
                pass

        for pattern, cve_id in CVE_PATTERNS:
            try:
                self._signatures.append(ThreatSignature(
                    name=f"cve:{cve_id}",
                    pattern=re.compile(pattern, re.IGNORECASE),
                    threat_type=ThreatType.CVE_ENDPOINT_SCAN,
                    threat_level=ThreatLevel.CRITICAL,
                    score=20,
                    description=f"Known CVE endpoint: {cve_id}",
                ))
            except re.error:
                pass

        for pattern in DATABASE_DUMP_PATTERNS:
            try:
                self._signatures.append(ThreatSignature(
                    name=f"db_dump:{pattern}",
                    pattern=re.compile(pattern, re.IGNORECASE),
                    threat_type=ThreatType.DATABASE_DUMP_PROBE,
                    threat_level=ThreatLevel.CRITICAL,
                    score=20,
                    description=f"Database dump probe: {pattern}",
                ))
            except re.error:
                pass

        for pattern in DIRECTORY_TRAVERSAL_PATTERNS:
            try:
                self._signatures.append(ThreatSignature(
                    name=f"dir_traversal:{pattern}",
                    pattern=re.compile(pattern, re.IGNORECASE),
                    threat_type=ThreatType.DIRECTORY_TRAVERSAL,
                    threat_level=ThreatLevel.HIGH,
                    score=10,
                    description=f"Directory traversal: {pattern}",
                ))
            except re.error:
                pass

        user_enum_sig = ThreatSignature(
            name="user_enumeration:wp_users",
            pattern=re.compile(r"wp-json/wp/v2/users", re.IGNORECASE),
            threat_type=ThreatType.USER_ENUMERATION,
            threat_level=ThreatLevel.HIGH,
            score=15,
            description="WordPress user enumeration attempt",
        )
        if user_enum_sig not in self._signatures:
            self._signatures.append(user_enum_sig)

        logger.info(f"Threat detector initialized with {len(self._signatures)} signatures")

    def add_alert_callback(self, callback):
        self._alert_callbacks.append(callback)

    def _cleanup(self):
        current_time = time.time()
        if current_time - self._last_cleanup < self.CLEANUP_INTERVAL:
            return

        expired_ips = [
            ip for ip, profile in self._profiles.items()
            if current_time - profile.last_seen > 86400
        ]
        for ip in expired_ips:
            del self._profiles[ip]

        while len(self._profiles) > self.MAX_PROFILES:
            oldest_ip = min(self._profiles, key=lambda ip: self._profiles[ip].last_seen)
            del self._profiles[oldest_ip]

        self._last_cleanup = current_time
        if expired_ips:
            logger.debug(f"Threat detector cleanup: removed {len(expired_ips)} expired profiles")

    def _get_or_create_profile(self, ip: str) -> IPThreatProfile:
        if ip not in self._profiles:
            self._profiles[ip] = IPThreatProfile(ip=ip)
        return self._profiles[ip]

    def analyze_request(self, ip: str, path: str, method: str = "GET") -> Optional[dict]:
        self._cleanup()

        profile = self._get_or_create_profile(ip)
        profile.request_count += 1
        profile.last_seen = time.time()

        matched_threats = []

        for sig in self._signatures:
            if sig.pattern.search(path):
                threat = {
                    "type": sig.threat_type.value,
                    "level": sig.threat_level.value,
                    "score": sig.score,
                    "name": sig.name,
                    "description": sig.description,
                    "path": path,
                    "method": method,
                    "timestamp": time.time(),
                }
                matched_threats.append(threat)
                profile.add_threat(threat)

        if matched_threats:
            threat_level = profile.get_threat_level()
            result = {
                "ip": ip,
                "threats": matched_threats,
                "total_score": profile.total_score,
                "threat_level": threat_level.value,
                "request_count": profile.request_count,
                "should_ban": threat_level in (ThreatLevel.HIGH, ThreatLevel.CRITICAL),
                "primary_threat": max(matched_threats, key=lambda t: t["score"]),
            }

            log_level = logging.ERROR if threat_level == ThreatLevel.CRITICAL else logging.WARNING
            logger.log(
                log_level,
                f"Threat detected - IP: {ip}, Path: {path}, "
                f"Level: {threat_level.value}, Score: {profile.total_score}, "
                f"Threats: {[t['name'] for t in matched_threats]}"
            )

            for callback in self._alert_callbacks:
                try:
                    callback(result)
                except Exception as e:
                    logger.error(f"Alert callback error: {e}")

            return result

        return None

    def get_profile(self, ip: str) -> Optional[IPThreatProfile]:
        return self._profiles.get(ip)

    def get_all_threat_profiles(self, min_score: int = 0) -> List[IPThreatProfile]:
        self._cleanup()
        return [
            p for p in self._profiles.values()
            if p.total_score >= min_score
        ]

    def get_threat_summary(self) -> dict:
        self._cleanup()
        profiles = list(self._profiles.values())
        return {
            "total_tracked_ips": len(profiles),
            "critical_threats": sum(1 for p in profiles if p.get_threat_level() == ThreatLevel.CRITICAL),
            "high_threats": sum(1 for p in profiles if p.get_threat_level() == ThreatLevel.HIGH),
            "medium_threats": sum(1 for p in profiles if p.get_threat_level() == ThreatLevel.MEDIUM),
            "low_threats": sum(1 for p in profiles if p.get_threat_level() == ThreatLevel.LOW),
            "signatures_loaded": len(self._signatures),
        }

    def reset_profile(self, ip: str) -> bool:
        if ip in self._profiles:
            del self._profiles[ip]
            return True
        return False


_threat_detector: Optional[ThreatDetector] = None


def get_threat_detector() -> ThreatDetector:
    global _threat_detector
    if _threat_detector is None:
        _threat_detector = ThreatDetector()
        logger.info("Threat detector initialized (singleton)")
    return _threat_detector
