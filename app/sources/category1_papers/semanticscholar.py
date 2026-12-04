"""Semantic Scholar Research Paper Adapter (Free, Public REST API)."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class SemanticScholarAdapter(BaseSourceAdapter):
    """Adapter for Semantic Scholar public API."""
    
    def __init__(self):
        super().__init__(
            name="Semantic Scholar",
            category=SourceCategory.CATEGORY_1_PAPERS,
            base_url="https://api.semanticscholar.org/graph/v1/paper/search",
            rate_limit_rps=1.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                params = {
                    "query": query,
                    "offset": offset,
                    "limit": min(limit, 25),
                    "fields": "title,authors,year,abstract,openAccessPdf,citationCount,externalIds"
                }
                resp = client.get(self.base_url, params=params)
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    for item in data:
                        authors = ", ".join(a.get("name", "") for a in item.get("authors", [])[:5])
                        ext_ids = item.get("externalIds", {})
                        doi = ext_ids.get("DOI")
                        oa_pdf = item.get("openAccessPdf", {})
                        pdf_url = oa_pdf.get("url") if oa_pdf else None
                        
                        results.append(SearchResultItem(
                            title=item.get("title") or "Untitled Paper",
                            authors=authors,
                            year=item.get("year"),
                            identifier=doi or ext_ids.get("ArXiv"),
                            source_name=self.name,
                            source_category=self.category,
                            url=f"https://www.semanticscholar.org/paper/{item.get('paperId')}",
                            download_url=pdf_url,
                            abstract=item.get("abstract"),
                            open_access=bool(pdf_url),
                            license="Open Access" if pdf_url else "Academic Metadata",
                            metadata={"citation_count": item.get("citationCount", 0)}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url, params={"query": "battery", "limit": 1})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

