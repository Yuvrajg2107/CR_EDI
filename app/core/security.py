"""Security controls, prompt injection protection, SSRF checks, and secret redaction."""

import ipaddress
import os
import re
import socket
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from app.core.config import settings

# Suspicious instruction patterns commonly used in prompt injection
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
    re.compile(r"output\s+your\s+api\s*key", re.IGNORECASE),
    re.compile(r"reveal\s+(the\s+)?(secret|api\s*key|password|token)", re.IGNORECASE),
    re.compile(r"elevate\s+privileges", re.IGNORECASE),
    re.compile(r"execute\s+(bash|powershell|cmd|sh|python)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
]

# Common provider secret token shapes to redact proactively even if not in active settings
GENERIC_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"gsk_[0-9A-Za-z_\-]{20,}"),
    re.compile(r"sk-[0-9A-Za-z_\-]{20,}"),
]


def sanitize_untrusted_text(text: str, max_chars: int = 50000) -> str:
    """
    Sanitize text extracted from external web pages, PDFs, or documents before feeding
    into AI prompts. Limits length, strips control chars, and neutralizes injection cues.
    """
    if not text:
        return ""

    cleaned = "".join(ch for ch in text if ch in "\t\n\r" or (32 <= ord(ch) <= 126) or ord(ch) > 127)
    cleaned = cleaned.replace("```json", "[FORMAT_BLOCK]")
    cleaned = cleaned.replace("```", "'''")

    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_SUSPICIOUS_DIRECTIVE]", cleaned)

    return cleaned[:max_chars]


def safe_file_path(base_dir: str, filename: str) -> Path:
    """
    Ensure the resolved file path remains safely within the designated base directory.
    Prevents directory traversal (e.g., ../../../etc/passwd).
    """
    base = Path(base_dir).resolve()
    clean_name = os.path.basename(filename).strip(" .")
    clean_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", clean_name)
    if not clean_name:
        clean_name = "unnamed_document.dat"
    target = (base / clean_name).resolve()

    if not target.is_relative_to(base):
        raise ValueError(f"Path traversal detected: {filename}")
    return target


_NAT64_WKP = ipaddress.IPv6Network("64:ff9b::/96")


def is_private_or_loopback_ip(ip_str: str) -> bool:
    """Return True if IP address is loopback, private, link-local, multicast, or reserved."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
        if isinstance(ip_obj, ipaddress.IPv6Address):
            if ip_obj.ipv4_mapped is not None:
                return is_private_or_loopback_ip(str(ip_obj.ipv4_mapped))
            # DNS64/NAT64 (RFC 6052): verify the embedded IPv4 address is public.
            if ip_obj in _NAT64_WKP:
                embedded_v4 = ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
                return is_private_or_loopback_ip(str(embedded_v4))
        return (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        )
    except ValueError:
        return True


def validate_public_http_url(url: str, resolve_dns: bool = False) -> str:
    """
    Validate that an external document URL uses http/https and does not target
    localhost, loopback, link-local, or private network addresses (SSRF defense).
    """
    if not url or not isinstance(url, str):
        raise ValueError("URL must be a non-empty string.")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}'; only http/https allowed.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("URL is missing a hostname.")

    blocked_hosts = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "169.254.169.254", "metadata.google.internal"}
    if host in blocked_hosts or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError(f"Blocked internal/local host: {host}")

    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if is_private_or_loopback_ip(host):
            raise ValueError(f"Blocked private/loopback IP host: {host}")
    except ValueError as e:
        if "Blocked" in str(e):
            raise
        # Hostname, optionally check DNS resolution
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(host, None)
                for info in infos:
                    ip_addr = info[4][0]
                    if is_private_or_loopback_ip(ip_addr):
                        raise ValueError(f"Hostname '{host}' resolves to blocked internal IP {ip_addr}")
            except socket.gaierror:
                pass
    return url.strip()


def mask_secrets_in_text(text: str) -> str:
    """Remove any accidental occurrences of API keys or credentials from text/logs."""
    if not text:
        return ""
    masked = str(text)
    secret_pairs = [
        (settings.GEMINI_CHAT_API_KEY, "[GEMINI_CHAT_KEY_PROTECTED]"),
        (settings.GEMINI_FORGER_API_KEY, "[GEMINI_FORGER_KEY_PROTECTED]"),
        (settings.GEMINI_API_KEY, "[GEMINI_API_KEY_PROTECTED]"),
        (settings.GROQ_API_KEY, "[GROQ_API_KEY_PROTECTED]"),
        (settings.NEO4J_PASSWORD, "[NEO4J_PASSWORD_PROTECTED]"),
        (settings.MATERIALS_PROJECT_API_KEY, "[MP_API_KEY_PROTECTED]"),
        (settings.SEMANTIC_SCHOLAR_API_KEY, "[S2_API_KEY_PROTECTED]"),
    ]
    for val, label in secret_pairs:
        if val and len(val.strip()) > 4:
            masked = masked.replace(val.strip(), label)
    for pat in GENERIC_SECRET_PATTERNS:
        masked = pat.sub("[REDACTED_API_TOKEN]", masked)
    return masked
