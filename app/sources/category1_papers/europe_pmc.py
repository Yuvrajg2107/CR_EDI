"""Europe PMC Research Paper Adapter (Free, Public REST API)."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class EuropePMCAdapter(BaseSourceAdapter):
    """Adapter for Europe PMC open access research publications."""
    
    def __init__(self):
        super().__init__(
            name="Europe PMC",
            category=SourceCategory.CATEGORY_1_PAPERS,
            base_url="https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            rate_limit_rps=2.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        for attempt in range(2):
            try:
                with self.get_client() as client:
                    params = {
                        "query": query,
                        "format": "json",
                        "pageSize": min(limit, 25),
                        "page": (offset // max(1, limit)) + 1,
                        "resultType": "lite",
                    }
                    resp = client.get(self.base_url, params=params, timeout=12.0)
                    if resp.status_code == 200 and resp.text.strip():
                        data = resp.json().get("resultList", {}).get("result", [])
                        for item in data:
                            doi = item.get("doi")
                            pmcid = item.get("pmcid")
                            pdf_url = f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmcid}&blobtype=pdf" if pmcid else None
                            xml_url = (
                                f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
                                if pmcid and item.get("isOpenAccess") == "Y" else None
                            )

                            results.append(SearchResultItem(
                                title=item.get("title", "Untitled Publication").rstrip("."),
                                authors=item.get("authorString"),
                                year=int(item.get("pubYear")) if item.get("pubYear") and str(item.get("pubYear")).isdigit() else None,
                                identifier=doi or pmcid or item.get("id"),
                                source_name=self.name,
                                source_category=self.category,
                                url=f"https://europepmc.org/article/{item.get('source', 'MED')}/{item.get('id')}",
                                download_url=xml_url or pdf_url,
                                abstract=item.get("abstractText"),
                                open_access=item.get("isOpenAccess") == "Y",
                                license="Open Access" if item.get("isOpenAccess") == "Y" else "Subscription Metadata",
                                metadata={"cited_by_count": item.get("citedByCount", 0), "pmcid": pmcid,
                                          "alternate_download_urls": [pdf_url] if xml_url and pdf_url else []},
                            ))
                        break
            except Exception as e:
                if attempt == 1:
                    logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(self.base_url, params={"query": "biosensor", "format": "json", "pageSize": 1})
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}

