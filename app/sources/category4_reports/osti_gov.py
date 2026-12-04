"""US Department of Energy OSTI Technical Reports Adapter (Free, Public REST API)."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class OstiGovAdapter(BaseSourceAdapter):
    """Adapter for US Department of Energy Office of Scientific and Technical Information (OSTI)."""
    
    def __init__(self):
        super().__init__(
            name="DOE OSTI Technical Reports",
            category=SourceCategory.CATEGORY_4_REPORTS,
            base_url="https://www.osti.gov/api/v1/records",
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
                    "rows": min(limit, 25),
                    "page": (offset // limit) + 1
                }
                resp = client.get(self.base_url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    # OSTI returns a list of records or dict with records
                    records = data if isinstance(data, list) else data.get("records", [])
                    for item in records:
                        osti_id = item.get("osti_id")
                        title = item.get("title", "Untitled Technical Report")
                        abstract = item.get("description")
                        
                        authors = ", ".join(
                            a.get("first_name", "") + " " + a.get("last_name", "")
                            for a in item.get("authors", [])[:5] if isinstance(a, dict)
                        )
                        date = item.get("publication_date")
                        year = int(date[:4]) if date and len(date) >= 4 else None
                        
                        doi = item.get("doi")
                        landing_url = f"https://www.osti.gov/biblio/{osti_id}" if osti_id else None
                        pdf_url = item.get("fulltext_url") or (f"https://www.osti.gov/servlets/purl/{osti_id}" if osti_id else None)
                        
                        results.append(SearchResultItem(
                            title=title,
                            authors=authors or "DOE Research Investigators",
                            year=year,
                            identifier=doi or f"OSTI:{osti_id}",
                            source_name=self.name,
                            source_category=self.category,
                            url=landing_url,
                            download_url=pdf_url,
                            abstract=abstract,
                            open_access=True,
                            license="US Government Public Document",
                            metadata={"research_org": item.get("research_org"), "osti_id": osti_id}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url, params={"q": "materials", "rows": 1})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

