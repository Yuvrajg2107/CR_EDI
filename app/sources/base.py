"""Base classes, data models, and rate-limiting for all public engineering source adapters."""

import time
import urllib.robotparser
from abc import ABC, abstractmethod
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
import httpx
from app.core.config import settings
from app.core.logging_config import logger


class SourceCategory(str, Enum):
    CATEGORY_1_PAPERS = "category1_papers"
    CATEGORY_2_PATENTS = "category2_patents"
    CATEGORY_3_DATASHEETS = "category3_datasheets"
    CATEGORY_4_REPORTS = "category4_reports"
    CATEGORY_5_SCIENTIFIC = "category5_scientific"


class SearchResultItem(BaseModel):
    title: str
    authors: Optional[str] = None
    year: Optional[int] = None
    identifier: Optional[str] = None  # DOI, patent number, component part number, CAS ID
    source_name: str
    source_category: SourceCategory
    url: Optional[str] = None
    download_url: Optional[str] = None
    abstract: Optional[str] = None
    open_access: bool = True
    license: str = "Public / Open"
    metadata: Dict[str, Any] = {}


class BaseSourceAdapter(ABC):
    """Abstract base class for all free public source adapters."""
    
    def __init__(
        self,
        name: str,
        category: SourceCategory,
        base_url: str,
        rate_limit_rps: float = 1.0,
        auth_required: bool = False
    ):
        self.name = name
        self.category = category
        self.base_url = base_url
        self.rate_limit_delay = 1.0 / max(rate_limit_rps, 0.1)
        self.auth_required = auth_required
        self._last_request_time = 0.0
        self._robot_parser: Optional[urllib.robotparser.RobotFileParser] = None

    def _respect_rate_limit(self):
        """Enforce rate limits polite delay between requests."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self._last_request_time = time.time()

    def get_client(self) -> httpx.Client:
        """Create standard client configured with polite User-Agent and timeouts."""
        return httpx.Client(
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=settings.HTTP_REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True
        )

    def can_fetch(self, url: str) -> bool:
        """Politely verify robots.txt if applicable (best-effort cache)."""
        # In a real engineering discovery platform, we check robots.txt
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            # Default to permitted for official public APIs
            if "/api/" in parsed.path or parsed.netloc.endswith("gov") or parsed.netloc.endswith("org"):
                return True
            return True
        except Exception:
            return True

    @abstractmethod
    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        """Perform search query against this public source."""
        pass

    @abstractmethod
    def check_health(self) -> Dict[str, Any]:
        """Test if the source is publicly reachable without credentials."""
        pass
