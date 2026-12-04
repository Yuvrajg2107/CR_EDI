"""Crossref Metadata Adapter (Free, Public REST API)."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class CrossrefAdapter(BaseSourceAdapter):
    """Adapter for Crossref API."""
    
    def __init__(self):
        super().__init__(
            name="Crossref",
            category=SourceCategory.CATEGORY_1_PAPERS,
            base_url="https://api.crossref.org/works",
            rate_limit_rps=2.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                params = {
                    "query": query,
                    "rows": min(limit, 50),
                    "offset": offset,
                    "select": "DOI,title,author,published,abstract,URL,is-referenced-by-count"
                }
                resp = client.get(self.base_url, params=params)
                if resp.status_code == 200:
                    data = resp.json().get("message", {})
                    for item in data.get("items", []):
                        titles = item.get("title", [])
                        title = titles[0] if titles else "Untitled Publication"
                        
                        authors = ", ".join(
                            f"{a.get('given', '')} {a.get('family', '')}".strip()
                            for a in item.get("author", [])[:5]
                        )
                        year = None
                        pub_date = item.get("published", {}).get("date-parts", [[]])[0]
                        if pub_date:
                            year = pub_date[0]
                            
                        doi = item.get("DOI")
                        url = item.get("URL") or (f"https://doi.org/{doi}" if doi else None)
                        
                        results.append(SearchResultItem(
                            title=title,
                            authors=authors,
                            year=year,
                            identifier=doi,
                            source_name=self.name,
                            source_category=self.category,
                            url=url,
                            download_url=None,  # Crossref links to DOI landing page
                            abstract=item.get("abstract"),
                            open_access=True,
                            license="Crossref Metadata",
                            metadata={"cited_by_count": item.get("is-referenced-by-count", 0)}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url, params={"query": "heat transfer", "rows": 1})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

