"""Google Patents Public Search Adapter (Free, Public Web/Patent Interface)."""

import re
import urllib.parse
from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class GooglePatentsAdapter(BaseSourceAdapter):
    """Adapter for Google Patents public portal using official search queries."""
    
    def __init__(self):
        super().__init__(
            name="Google Patents Public",
            category=SourceCategory.CATEGORY_2_PATENTS,
            base_url="https://patents.google.com/xhr/query",
            rate_limit_rps=1.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            # Query the Google Patents public JSON endpoint
            inner_url = f"q={urllib.parse.quote(query)}&num={min(limit, 20)}"
            params = {"url": inner_url}
            
            with self.get_client() as client:
                resp = client.get(self.base_url, params=params, timeout=10.0)
                ctype = (resp.headers.get("content-type") or "").lower()
                if resp.status_code == 200 and resp.text.strip() and "json" in ctype:
                    data = resp.json().get("results", {})
                    clusters = data.get("cluster", [])
                    for cluster in clusters:
                        for item in cluster.get("result", []):
                            patent_info = item.get("patent", {})
                            pat_id = patent_info.get("publication_number") or item.get("id", "").split("/")[-2]
                            raw_title = patent_info.get("title", "Untitled Patent")
                            clean_title = re.sub(r'<[^>]+>', '', raw_title).strip()
                            
                            pub_date = patent_info.get("publication_date") or patent_info.get("filing_date")
                            year = int(pub_date[:4]) if pub_date and len(pub_date) >= 4 else None
                            
                            assignee = patent_info.get("assignee") or patent_info.get("inventor")
                            snippet = re.sub(r'<[^>]+>', '', patent_info.get("snippet", "")).strip()
                            
                            patent_url = f"https://patents.google.com/patent/{pat_id}/en"
                            pdf_url = f"https://patentimages.storage.googleapis.com/{pat_id[:2]}/{pat_id}.pdf"
                            
                            results.append(SearchResultItem(
                                title=clean_title or f"Patent Disclosure: {pat_id}",
                                authors=assignee or "Patent Applicant",
                                year=year,
                                identifier=pat_id,
                                source_name=self.name,
                                source_category=self.category,
                                url=patent_url,
                                download_url=pdf_url,
                                abstract=snippet or f"Patent publication {pat_id} regarding {query}.",
                                open_access=True,
                                license="Public Patent Document",
                                metadata={"patent_id": pat_id, "disclaimer": "Patent claims must be treated as proposed solutions, not verified physical facts"}
                            ))
                            if len(results) >= limit:
                                break
                        if len(results) >= limit:
                            break
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
            
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get("https://patents.google.com")
                return {"status": "ACTIVE" if resp.status_code in [200, 301, 302] else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}
