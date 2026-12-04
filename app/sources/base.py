"""Base classes, capability profiles, and rate-limiting for engineering source adapters."""

import time
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional
import httpx
from pydantic import BaseModel
from app.core.config import settings
from app.core.logging_config import logger
from app.core.security import validate_public_http_url


class SourceCategory(str, Enum):
    CATEGORY_1_PAPERS = "category1_papers"
    CATEGORY_2_PATENTS = "category2_patents"
    CATEGORY_3_DATASHEETS = "category3_datasheets"
    CATEGORY_4_REPORTS = "category4_reports"
    CATEGORY_5_SCIENTIFIC = "category5_scientific"


class SourceAvailability(str, Enum):
    AVAILABLE = "AVAILABLE"
    CONFIG_REQUIRED = "CONFIG_REQUIRED"
    RATE_LIMITED = "RATE_LIMITED"
    TEMPORARILY_UNAVAILABLE = "TEMPORARILY_UNAVAILABLE"
    METADATA_ONLY = "METADATA_ONLY"
    FULL_TEXT_SUPPORTED = "FULL_TEXT_SUPPORTED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


class SearchResultItem(BaseModel):
    title: str
    authors: Optional[str] = None
    year: Optional[int] = None
    identifier: Optional[str] = None
    source_name: str
    source_category: SourceCategory
    url: Optional[str] = None
    download_url: Optional[str] = None
    abstract: Optional[str] = None
    open_access: bool = True
    license: str = "Public / Open"
    metadata: Dict[str, Any] = {}


class BaseSourceAdapter(ABC):
    """Abstract base class for all public engineering source adapters."""

    def __init__(
        self,
        name: str,
        category: SourceCategory,
        base_url: str,
        rate_limit_rps: float = 1.0,
        auth_required: bool = False,
        supports_full_text: bool = False,
        metadata_only: bool = False,
        config_key_name: Optional[str] = None,
    ):
        self.name = name
        self.category = category
        self.base_url = base_url
        self.rate_limit_delay = 1.0 / max(rate_limit_rps, 0.1)
        self.auth_required = auth_required
        self.supports_full_text = supports_full_text
        self.metadata_only = metadata_only
        self.config_key_name = config_key_name
        self._last_request_time = 0.0
        self.last_error: Optional[str] = None
        self.last_status: str = SourceAvailability.AVAILABLE.value

    def _respect_rate_limit(self):
        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self._last_request_time = time.time()

    def get_client(self) -> httpx.Client:
        return httpx.Client(
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=settings.HTTP_REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True,
        )

    def can_fetch(self, url: str) -> bool:
        try:
            validate_public_http_url(url)
            return True
        except ValueError as exc:
            logger.warning(f"[{self.name}] Blocked unsafe URL '{url}': {exc}")
            return False

    def get_capability_profile(self) -> Dict[str, Any]:
        config_ok = True
        if self.auth_required and self.config_key_name:
            config_ok = bool(getattr(settings, self.config_key_name, None))
        capabilities = [
            SourceAvailability.FULL_TEXT_SUPPORTED.value
            if self.supports_full_text
            else SourceAvailability.METADATA_ONLY.value
        ]
        if not config_ok:
            status = SourceAvailability.CONFIG_REQUIRED.value
        else:
            status = self.last_status
        return {
            "name": self.name,
            "category": self.category.value,
            "base_url": self.base_url,
            "auth_required": self.auth_required,
            "config_required": not config_ok,
            "supports_full_text": self.supports_full_text,
            "metadata_only": self.metadata_only,
            "rate_limit_delay_sec": round(self.rate_limit_delay, 2),
            "free_tier": True,
            "availability": status,
            "capabilities": capabilities,
            "last_error": self.last_error,
        }

    @abstractmethod
    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        pass

    @abstractmethod
    def check_health(self) -> Dict[str, Any]:
        pass
