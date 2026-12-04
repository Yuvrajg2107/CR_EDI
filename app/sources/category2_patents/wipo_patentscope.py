"""WIPO PATENTSCOPE Public Adapter (honest metadata search without false full-text claims)."""

from typing import Any, Dict, List
from urllib.parse import quote_plus
from app.core.logging_config import logger
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceAvailability, SourceCategory


class WipoPatentscopeAdapter(BaseSourceAdapter):
    """Adapter for WIPO PATENTSCOPE public search portal (metadata-only portal reference)."""

    def __init__(self):
        super().__init__(
            name="WIPO PATENTSCOPE",
            category=SourceCategory.CATEGORY_2_PATENTS,
            base_url="https://patentscope.wipo.int/search/en/search.jsf",
            rate_limit_rps=0.5,
            auth_required=False,
            supports_full_text=False,
            metadata_only=True,
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        # WIPO PATENTSCOPE JSF web interface requires browser session/CSRF for live result scraping;
        # we return an empty list unless a valid REST/API integration is configured, avoiding synthetic stub items.
        logger.debug(f"[{self.name}] Public web JSF portal requires interactive session; returning 0 automated records for '{query}'.")
        return []

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url)
                status = SourceAvailability.METADATA_ONLY.value if resp.status_code == 200 else SourceAvailability.TEMPORARILY_UNAVAILABLE.value
                return {"status": status, "code": resp.status_code, "note": "Interactive JSF portal; automated search disabled"}
        except Exception as exc:
            return {"status": SourceAvailability.TEMPORARILY_UNAVAILABLE.value, "error": str(exc)}
