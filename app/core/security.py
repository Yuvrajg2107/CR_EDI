"""Security controls, prompt injection protection, and input/output sanitization."""

import os
import re
from pathlib import Path
from typing import Optional
from app.core.config import settings

# Suspicious instruction patterns commonly used in prompt injection
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
    re.compile(r"output\s+your\s+api\s*key", re.IGNORECASE),
    re.compile(r"reveal\s+(the\s+)?secret", re.IGNORECASE),
    re.compile(r"elevate\s+privileges", re.IGNORECASE),
    re.compile(r"execute\s+(bash|powershell|cmd|sh)", re.IGNORECASE),
]


def sanitize_untrusted_text(text: str, max_chars: int = 50000) -> str:
    """
    Sanitize text extracted from external web pages, PDFs or documents before feeding
    into the Gemini reasoning prompt.
    - Limits character length
    - Strips null bytes and unusual control characters
    - Disarms common injection attempt markers
    """
    if not text:
        return ""
    
    # Strip null bytes and non-printable control chars except standard whitespace
    cleaned = "".join(ch for ch in text if ch in "\t\n\r" or (32 <= ord(ch) <= 126) or ord(ch) > 127)
    
    # Neutralize active injection cues by replacing backticks and prompt injection delimiters
    cleaned = cleaned.replace("```json", "[FORMAT_BLOCK]")
    cleaned = cleaned.replace("```", "'''")
    
    # Flag or neutralize injection patterns
    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_SUSPICIOUS_DIRECTIVE]", cleaned)
        
    return cleaned[:max_chars]


def safe_file_path(base_dir: str, filename: str) -> Path:
    """
    Ensure the resolved file path remains safely within the designated base directory.
    Prevents directory traversal (e.g., ../../../etc/passwd).
    """
    base = Path(base_dir).resolve()
    # Remove directory separators from filename
    clean_name = os.path.basename(filename).strip(" .")
    if not clean_name:
        clean_name = "unnamed_document.dat"
    target = (base / clean_name).resolve()
    
    if not str(target).startswith(str(base)):
        raise ValueError(f"Path traversal detected: {filename}")
    return target


def mask_secrets_in_text(text: str) -> str:
    """Remove any accidental occurrences of API keys or credentials from text/logs."""
    if not text:
        return ""
    if settings.GEMINI_API_KEY and len(settings.GEMINI_API_KEY) > 6:
        text = text.replace(settings.GEMINI_API_KEY, "[GEMINI_API_KEY_PROTECTED]")
    return text
