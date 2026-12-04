"""NASA Technical Reports Server (NTRS) Open REST API Adapter."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class NasaNtrsAdapter(BaseSourceAdapter):
    """Adapter for NASA Technical Reports Server public API."""
    
    def __init__(self):
        super().__init__(
            name="NASA NTRS",
            category=SourceCategory.CATEGORY_4_REPORTS,
            base_url="https://ntrs.nasa.gov/api/citations/search",
            rate_limit_rps=1.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                params = {
                    "q": query,
                    "page": {"size": min(limit, 25), "from": offset}
                }
                resp = client.post(self.base_url, json=params)
                if resp.status_code == 200:
                    data = resp.json().get("results", [])
                    for item in data:
                        title = item.get("title", "Untitled NASA Technical Report")
                        abstract = item.get("abstract")
                        
                        authors = ", ".join(
                            a.get("name", "") for a in item.get("authorAffiliations", [])[:5] if a.get("name")
                        )
                        date = item.get("publicationDate") or item.get("created")
                        year = int(date[:4]) if date and len(date) >= 4 else None
                        
                        record_id = item.get("id")
                        landing_url = f"https://ntrs.nasa.gov/citations/{record_id}" if record_id else None
                        
                        pdf_url = None
                        downloads = item.get("downloads", [])
                        for dl in downloads:
                            if dl.get("links", {}).get("pdf"):
                                pdf_url = f"https://ntrs.nasa.gov{dl['links']['pdf']}"
                                break
                                
                        results.append(SearchResultItem(
                            title=title,
                            authors=authors or "NASA Engineering Team",
                            year=year,
                            identifier=f"NASA-NTRS:{record_id}",
                            source_name=self.name,
                            source_category=self.category,
                            url=landing_url,
                            download_url=pdf_url,
                            abstract=abstract,
                            open_access=True,
                            license="US Government Work (Public Domain)",
                            metadata={"subject_categories": item.get("subjectCategories", [])}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.post(self.base_url, json={"q": "thermal protection", "page": {"size": 1, "from": 0}})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

