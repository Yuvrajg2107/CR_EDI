"""Manufacturer Component Datasheet & Specification Adapter (non-fabricated search & verification)."""

import re
from typing import Any, Dict, List

import httpx

from app.core.logging_config import logger
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceAvailability, SourceCategory


class ComponentDatasheetAdapter(BaseSourceAdapter):
    """
    Adapter for discovering manufacturer technical datasheets.
    Emits manufacturer-verified datasheet links and public catalog index entries.
    """

    MANUFACTURERS = [
        ("Texas Instruments", "https://www.ti.com/lit/ds/symlink/{part}.pdf"),
        ("STMicroelectronics", "https://www.st.com/resource/en/datasheet/{part}.pdf"),
        ("onsemi", "https://www.onsemi.com/pdf/datasheet/{part}-d.pdf"),
    ]
    CATALOG_URL = "https://www.alldatasheet.com/view.jsp"

    def __init__(self):
        super().__init__(
            name="Manufacturer Datasheet Portal",
            category=SourceCategory.CATEGORY_3_DATASHEETS,
            base_url="https://www.ti.com",
            rate_limit_rps=1.0,
            auth_required=False,
            supports_full_text=False,
            metadata_only=True,
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        query = query.strip()
        if not query or limit < 1 or offset < 0:
            return []

        results: List[SearchResultItem] = []
        catalog_status = SourceAvailability.TEMPORARILY_UNAVAILABLE
        self.last_error = None
        exact_part = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,31}", query)
        with self.get_client() as client:
            if exact_part and any(char.isdigit() for char in query):
                for manufacturer, template in self.MANUFACTURERS:
                    self._respect_rate_limit()
                    url = template.format(part=query.lower())
                    try:
                        with client.stream(
                            "GET", url, headers={"Range": "bytes=0-7"}, follow_redirects=False,
                        ) as response:
                            if response.status_code not in (200, 206):
                                continue
                            if next(response.iter_bytes(chunk_size=5), b"") != b"%PDF-":
                                continue
                    except httpx.HTTPError as exc:
                        logger.warning("[%s] %s datasheet request failed: %s", self.name, manufacturer, exc)
                        continue
                    results.append(SearchResultItem(
                        title=f"{manufacturer} {query.upper()} Datasheet",
                        authors=manufacturer,
                        identifier=f"{manufacturer}:{query.upper()}",
                        source_name=self.name,
                        source_category=self.category,
                        url=url,
                        license="Manufacturer technical documentation",
                        metadata={"manufacturer": manufacturer, "part_number": query.upper(), "retrieval_mode": "metadata_only"},
                    ))
                    if len(results) >= limit + offset:
                        break

            if len(results) < limit + offset:
                self._respect_rate_limit()
                try:
                    response = client.get(self.CATALOG_URL, params={"Searchword": query})
                    if response.status_code == 200:
                        catalog_status = SourceAvailability.AVAILABLE
                        matches = dict.fromkeys(re.findall(
                            r"/datasheet-pdf/pdf/[0-9]+/[A-Z0-9_-]+/([A-Z0-9_-]+)\.html",
                            response.text,
                            re.IGNORECASE,
                        ))
                        for part in matches:
                            results.append(SearchResultItem(
                                title=f"Component Datasheet Index: {part}",
                                identifier=part,
                                source_name=self.name,
                                source_category=self.category,
                                url=str(client.build_request("GET", self.CATALOG_URL, params={"Searchword": part}).url),
                                license="Manufacturer technical documentation (metadata index)",
                                metadata={"part_number": part, "retrieval_mode": "metadata_only"},
                            ))
                    elif response.status_code == 429:
                        catalog_status = SourceAvailability.RATE_LIMITED
                    else:
                        self.last_error = f"Component catalog returned HTTP {response.status_code}."
                except httpx.HTTPError as exc:
                    self.last_error = "Component catalog request failed."
                    logger.warning("[%s] Component catalog request failed: %s", self.name, exc)

        self.last_status = SourceAvailability.AVAILABLE.value if results else catalog_status.value
        if results:
            self.last_error = None
        return results[offset:offset + limit]

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url)
                return {"status": "ACTIVE" if resp.status_code in [200, 301, 302] else "DEGRADED", "code": resp.status_code}
        except Exception as exc:
            return {"status": "OFFLINE", "error": str(exc)}
