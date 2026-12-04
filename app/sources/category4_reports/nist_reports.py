"""NIST Technical Series Publications Adapter (no synthetic fallback results)."""

import re
from typing import Any, Dict, List
from urllib.parse import quote_plus
from app.core.logging_config import logger
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceAvailability, SourceCategory


class NistReportsAdapter(BaseSourceAdapter):
    """Adapter for NIST Technical Publications and Measurement Standards."""

    def __init__(self):
        super().__init__(
            name="NIST Technical Publications",
            category=SourceCategory.CATEGORY_4_REPORTS,
            base_url="https://www.nist.gov/publications",
            rate_limit_rps=1.0,
            auth_required=False,
            supports_full_text=False,
            metadata_only=True,
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                search_url = f"https://www.nist.gov/publications/search?keywords={quote_plus(query)}"
                resp = client.get(search_url)
                if resp.status_code == 200:
                    matches = list(set(re.findall(r'href="(/publications/[^"#\s]+)"', resp.text)))
                    for match in matches[:limit]:
                        slug = match.split("/")[-1].replace("-", " ").title()
                        pub_url = f"https://www.nist.gov{match}"
                        results.append(
                            SearchResultItem(
                                title=f"NIST Publication: {slug}",
                                authors="National Institute of Standards and Technology",
                                year=None,
                                identifier=f"NIST:{match.split('/')[-1]}",
                                source_name=self.name,
                                source_category=self.category,
                                url=pub_url,
                                download_url=None,
                                abstract=f"NIST publication link discovered for query '{query}'.",
                                open_access=True,
                                license="US Federal Government Work (Public Domain)",
                                metadata={"nist_path": match, "retrieval_mode": "metadata_only"},
                            )
                        )
                    self.last_status = SourceAvailability.AVAILABLE.value
                    self.last_error = None
                elif resp.status_code == 429:
                    self.last_status = SourceAvailability.RATE_LIMITED.value
                else:
                    self.last_status = SourceAvailability.TEMPORARILY_UNAVAILABLE.value
                    self.last_error = f"HTTP {resp.status_code}"
        except Exception as exc:
            self.last_status = SourceAvailability.TEMPORARILY_UNAVAILABLE.value
            self.last_error = str(exc)
            logger.warning(f"[{self.name}] Search failed: {exc}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url)
                return {"status": "ACTIVE" if resp.status_code in [200, 301, 302] else "DEGRADED", "code": resp.status_code}
        except Exception as exc:
            return {"status": "OFFLINE", "error": str(exc)}
