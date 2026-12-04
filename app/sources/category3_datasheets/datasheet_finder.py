"""Manufacturer Component Datasheet & Specification Adapter (non-fabricated search & verification)."""

import re
from typing import Any, Dict, List
from urllib.parse import quote_plus
from app.core.logging_config import logger
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceAvailability, SourceCategory


class ComponentDatasheetAdapter(BaseSourceAdapter):
    """
    Adapter for discovering manufacturer technical datasheets.
    Only emits verified public datasheet hits or explicit manufacturer search portals
    (never fabricates unverified direct PDF download URLs).
    """

    MANUFACTURERS = [
        {"name": "Texas Instruments", "doc_domain": "ti.com"},
        {"name": "STMicroelectronics", "doc_domain": "st.com"},
        {"name": "Infineon Technologies", "doc_domain": "infineon.com"},
        {"name": "Analog Devices", "doc_domain": "analog.com"},
        {"name": "NXP Semiconductors", "doc_domain": "nxp.com"},
        {"name": "Microchip Technology", "doc_domain": "microchip.com"},
        {"name": "onsemi", "doc_domain": "onsemi.com"},
    ]

    def __init__(self):
        super().__init__(
            name="Manufacturer Datasheet Portal",
            category=SourceCategory.CATEGORY_3_DATASHEETS,
            base_url="https://www.alldatasheet.com",
            rate_limit_rps=1.0,
            auth_required=False,
            supports_full_text=False,
            metadata_only=True,
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []

        # Query public component catalog index (AllDataSheet)
        try:
            with self.get_client() as client:
                search_url = f"https://www.alldatasheet.com/view.jsp?Searchword={quote_plus(query)}"
                resp = client.get(search_url)
                if resp.status_code == 200:
                    matches = list(
                        set(re.findall(r'/datasheet-pdf/pdf/[0-9]+/[A-Z0-9_\-]+/([A-Z0-9_\-]+)\.html', resp.text))
                    )
                    for match in matches[:limit]:
                        results.append(
                            SearchResultItem(
                                title=f"Component Datasheet Index: {match}",
                                authors="Component Manufacturer",
                                year=None,
                                identifier=match,
                                source_name=self.name,
                                source_category=self.category,
                                url=f"https://www.alldatasheet.com/view.jsp?Searchword={quote_plus(match)}",
                                download_url=None,  # Webpage index; do not fabricate unverified PDF endpoints
                                abstract=f"Public datasheet catalog index entry for component '{match}' matching query '{query}'.",
                                open_access=True,
                                license="Manufacturer Technical Documentation (Metadata Index)",
                                metadata={"part_number": match, "retrieval_mode": "metadata_only"},
                            )
                        )
                    self.last_status = SourceAvailability.AVAILABLE.value
                    self.last_error = None
                elif resp.status_code == 429:
                    self.last_status = SourceAvailability.RATE_LIMITED.value
                else:
                    self.last_status = SourceAvailability.TEMPORARILY_UNAVAILABLE.value
        except Exception as exc:
            self.last_status = SourceAvailability.TEMPORARILY_UNAVAILABLE.value
            self.last_error = str(exc)
            logger.warning(f"[{self.name}] Public index search failed: {exc}")

        return results[:limit]

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get("https://www.ti.com")
                return {"status": "ACTIVE" if resp.status_code in [200, 301, 302] else "DEGRADED", "code": resp.status_code}
        except Exception as exc:
            return {"status": "OFFLINE", "error": str(exc)}
