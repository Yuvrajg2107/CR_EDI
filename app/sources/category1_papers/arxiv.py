"""arXiv Research Paper Adapter (Free, Public Open-Access API)."""

import xml.etree.ElementTree as ET
from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class ArxivAdapter(BaseSourceAdapter):
    """Adapter for arXiv public repository."""
    
    def __init__(self):
        super().__init__(
            name="arXiv",
            category=SourceCategory.CATEGORY_1_PAPERS,
            base_url="http://export.arxiv.org/api/query",
            rate_limit_rps=1.0,  # arXiv requests 1 request per 3 seconds for bulk, 1 rps for light query
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                params = {
                    "search_query": f"all:{query}",
                    "start": offset,
                    "max_results": min(limit, 30),
                    "sortBy": "relevance",
                    "sortOrder": "descending"
                }
                resp = client.get(self.base_url, params=params)
                if resp.status_code == 200:
                    root = ET.fromstring(resp.content)
                    ns = {"atom": "http://www.w3.org/2005/Atom"}
                    
                    for entry in root.findall("atom:entry", ns):
                        title = entry.findtext("atom:title", namespaces=ns)
                        if title:
                            title = " ".join(title.split())
                        else:
                            title = "Untitled Paper"
                            
                        summary = entry.findtext("atom:summary", namespaces=ns)
                        if summary:
                            summary = " ".join(summary.split())
                            
                        published = entry.findtext("atom:published", namespaces=ns)
                        year = int(published[:4]) if published and len(published) >= 4 else None
                        
                        id_url = entry.findtext("atom:id", namespaces=ns)
                        arxiv_id = id_url.split("/abs/")[-1] if id_url and "/abs/" in id_url else id_url
                        
                        authors = []
                        for author in entry.findall("atom:author", ns):
                            name = author.findtext("atom:name", namespaces=ns)
                            if name:
                                authors.append(name)
                                
                        pdf_url = None
                        for link in entry.findall("atom:link", ns):
                            if link.attrib.get("title") == "pdf":
                                pdf_url = link.attrib.get("href")
                                break
                        if not pdf_url and arxiv_id:
                            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
                            
                        results.append(SearchResultItem(
                            title=title,
                            authors=", ".join(authors[:5]),
                            year=year,
                            identifier=f"arxiv:{arxiv_id}",
                            source_name=self.name,
                            source_category=self.category,
                            url=id_url,
                            download_url=pdf_url,
                            abstract=summary,
                            open_access=True,
                            license="arXiv Non-exclusive distribution license / CC-BY",
                            metadata={"arxiv_id": arxiv_id}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url, params={"search_query": "all:optics", "max_results": 1})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

