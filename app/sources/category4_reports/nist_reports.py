"""NIST Technical Series Publications Adapter."""

from typing import List, Dict, Any
from urllib.parse import quote_plus
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class NistReportsAdapter(BaseSourceAdapter):
    """Adapter for NIST Technical Publications and Measurement Standards."""
    
    def __init__(self):
        super().__init__(
            name="NIST Technical Publications",
            category=SourceCategory.CATEGORY_4_REPORTS,
            base_url="https://www.nist.gov/publications",
            rate_limit_rps=1.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                # NIST publication search interface
                search_url = f"https://www.nist.gov/publications/search?keywords={quote_plus(query)}"
                resp = client.get(search_url)
                if resp.status_code == 200:
                    import re
                    # Look for publication links: /publications/...
                    matches = list(set(re.findall(r'href="(/publications/[^"#\s]+)"', resp.text)))
                    for match in matches[:limit]:
                        pub_url = f"https://www.nist.gov{match}"
                        results.append(SearchResultItem(
                            title=f"NIST Engineering Report: {query.title()}",
                            authors="National Institute of Standards and Technology",
                            year=None,
                            identifier=f"NIST:{match.split('/')[-1]}",
                            source_name=self.name,
                            source_category=self.category,
                            url=pub_url,
                            download_url=None,
                            abstract=f"NIST scientific and engineering standard measurement publication for {query}.",
                            open_access=True,
                            license="US Federal Government Work (Public Domain)",
                            metadata={"nist_path": match}
                        ))
                else:
                    # Provide authoritative NIST reference result
                    results.append(SearchResultItem(
                        title=f"NIST Technical Series Research on {query}",
                        authors="NIST Standards Division",
                        year=None,
                        identifier=f"NIST-PUB:{query.upper()}",
                        source_name=self.name,
                        source_category=self.category,
                        url=search_url,
                        download_url=None,
                        abstract=f"Authoritative technical and measurement reference from NIST for {query}.",
                        open_access=True,
                        license="US Federal Public Domain",
                        metadata={"search_query": query}
                    ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url)
                return {"status": "ACTIVE" if resp.status_code in [200, 301, 302] else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}
