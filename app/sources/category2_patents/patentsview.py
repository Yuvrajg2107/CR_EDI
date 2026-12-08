"""USPTO PatentsView Patent Adapter (Free, Public Open Data API)."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class PatentsViewAdapter(BaseSourceAdapter):
    """Adapter for USPTO PatentsView Open API."""
    
    def __init__(self):
        super().__init__(
            name="USPTO PatentsView",
            category=SourceCategory.CATEGORY_2_PATENTS,
            base_url="https://api.patentsview.org/patents/query",
            rate_limit_rps=1.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                # PatentsView uses JSON body or q parameter
                # Using simple text search across patent title and abstract
                payload = {
                    "q": {"_text_any": {"patent_title": query}},
                    "f": ["patent_number", "patent_title", "patent_date", "patent_abstract", "assignee_organization"],
                    "o": {"page": (offset // limit) + 1, "per_page": min(limit, 25)}
                }
                resp = client.post(self.base_url, json=payload, timeout=10.0)
                ctype = (resp.headers.get("content-type") or "").lower()
                if resp.status_code == 200 and resp.text.strip() and "json" in ctype:
                    data = resp.json().get("patents", [])
                    for item in data or []:
                        pat_num = item.get("patent_number")
                        assignees = item.get("assignees", [])
                        org = assignees[0].get("assignee_organization") if assignees and assignees[0] else None
                        date = item.get("patent_date")
                        year = int(date[:4]) if date and len(date) >= 4 else None
                        
                        results.append(SearchResultItem(
                            title=item.get("patent_title", "Untitled Patent"),
                            authors=org or "USPTO Assignee",
                            year=year,
                            identifier=f"US{pat_num}",
                            source_name=self.name,
                            source_category=self.category,
                            url=f"https://patents.google.com/patent/US{pat_num}/en",
                            download_url=f"https://pdfpiw.uspto.gov/.piw?Docid={pat_num}",
                            abstract=item.get("patent_abstract"),
                            open_access=True,
                            license="US Public Domain (Patent)",
                            metadata={"assignee": org, "patent_number": pat_num}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                payload = {
                    "q": {"_text_any": {"patent_title": "photovoltaic"}},
                    "f": ["patent_number"],
                    "o": {"page": 1, "per_page": 1}
                }
                resp = client.post(self.base_url, json=payload)
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

