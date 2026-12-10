"""OpenAlex Open Research Paper Adapter (Free, Public REST API)."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class OpenAlexAdapter(BaseSourceAdapter):
    """Adapter for OpenAlex catalog of scholarly works."""
    
    def __init__(self):
        super().__init__(
            name="OpenAlex",
            category=SourceCategory.CATEGORY_1_PAPERS,
            base_url="https://api.openalex.org/works",
            rate_limit_rps=2.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                params = {
                    "search": query,
                    "per-page": min(limit, 50),
                    "page": (offset // limit) + 1,
                    "filter": "is_oa:true"
                }
                resp = client.get(self.base_url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    for item in data.get("results", []):
                        authors = ", ".join(
                            a.get("author", {}).get("display_name", "")
                            for a in item.get("authorships", [])[:5]
                        )
                        # OpenAlex stores abstract inverted index
                        abstract = None
                        inv_index = item.get("abstract_inverted_index")
                        if inv_index:
                            words = {}
                            for word, positions in inv_index.items():
                                for pos in positions:
                                    words[pos] = word
                            abstract = " ".join(words[p] for p in sorted(words.keys()))
                        
                        doi = item.get("doi")
                        access = item.get("open_access") or {}
                        locations = [item.get("best_oa_location") or {}, *(item.get("locations") or [])]
                        pdf_urls = [location["pdf_url"] for location in locations
                                    if location.get("pdf_url") and location.get("is_oa") is not False]
                        download_urls = list(dict.fromkeys([*pdf_urls, access.get("oa_url")]))
                        download_urls = [url for url in download_urls if url][:3]
                        
                        results.append(SearchResultItem(
                            title=item.get("display_name") or item.get("title") or "Untitled Paper",
                            authors=authors,
                            year=item.get("publication_year"),
                            identifier=doi,
                            source_name=self.name,
                            source_category=self.category,
                            url=item.get("id"),
                            download_url=download_urls[0] if download_urls else None,
                            abstract=abstract[:2000] if abstract else None,
                            open_access=access.get("is_oa", True),
                            license=access.get("oa_status") or "Open Access",
                            metadata={"cited_by_count": item.get("cited_by_count", 0),
                                      "alternate_download_urls": download_urls[1:]}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url, params={"search": "semiconductor", "per-page": 1})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

