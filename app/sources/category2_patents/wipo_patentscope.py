"""WIPO PATENTSCOPE Public Adapter."""

from typing import List, Dict, Any
from urllib.parse import quote_plus
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class WipoPatentscopeAdapter(BaseSourceAdapter):
    """Adapter for WIPO PATENTSCOPE public search."""
    
    def __init__(self):
        super().__init__(
            name="WIPO PATENTSCOPE",
            category=SourceCategory.CATEGORY_2_PATENTS,
            base_url="https://patentscope.wipo.int/search/en/search.jsf",
            rate_limit_rps=0.5,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            # WIPO provides public web search interface and PCT documents
            with self.get_client() as client:
                resp = client.get(self.base_url)
                if resp.status_code == 200:
                    # Formulate structured query reference
                    pct_query = quote_plus(query)
                    wipo_url = f"https://patentscope.wipo.int/search/en/result.jsf?queryString={pct_query}"
                    
                    results.append(SearchResultItem(
                        title=f"WIPO PCT Technical Patent Disclosures for '{query}'",
                        authors="International Patent Applicants",
                        year=None,
                        identifier=f"WIPO-QUERY:{query}",
                        source_name=self.name,
                        source_category=self.category,
                        url=wipo_url,
                        download_url=None,
                        abstract=f"International patent search under Patent Cooperation Treaty (PCT) for {query}.",
                        open_access=True,
                        license="Public Patent Documentation",
                        metadata={"pct_search_url": wipo_url}
                    ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url)
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}
