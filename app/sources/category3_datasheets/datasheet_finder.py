"""Manufacturer Component Datasheet & Specification Adapter (Free, Public Manufacturer Search)."""

from typing import List, Dict, Any
from urllib.parse import quote_plus
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class ComponentDatasheetAdapter(BaseSourceAdapter):
    """
    Adapter for discovering and indexing manufacturer technical datasheets
    from leading semiconductor and component manufacturers (TI, ST, Infineon, NXP, Microchip).
    Prioritizes official OEM technical documentation over distributor catalogs.
    """
    
    # Authoritative manufacturer portal documentation endpoints
    MANUFACTURERS = [
        {"name": "Texas Instruments", "doc_domain": "ti.com", "search_fmt": "https://www.ti.com/lit/ds/symlink/{part}.pdf"},
        {"name": "STMicroelectronics", "doc_domain": "st.com", "search_fmt": "https://www.st.com/resource/en/datasheet/{part}.pdf"},
        {"name": "Infineon Technologies", "doc_domain": "infineon.com", "search_fmt": "https://www.infineon.com/dgdl/{part}.pdf"},
        {"name": "NXP Semiconductors", "doc_domain": "nxp.com", "search_fmt": "https://www.nxp.com/docs/en/data-sheet/{part}.pdf"},
        {"name": "Microchip Technology", "doc_domain": "microchip.com", "search_fmt": "https://ww1.microchip.com/downloads/en/DeviceDoc/{part}.pdf"}
    ]
    
    def __init__(self):
        super().__init__(
            name="Manufacturer Datasheet Portal",
            category=SourceCategory.CATEGORY_3_DATASHEETS,
            base_url="https://www.alldatasheet.com",
            rate_limit_rps=1.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        clean_part = query.strip().replace(" ", "-").upper()
        
        # 1. Synthesize manufacturer documentation direct URLs
        for mfr in self.MANUFACTURERS:
            doc_url = mfr["search_fmt"].format(part=clean_part.lower())
            landing_url = f"https://www.{mfr['doc_domain']}/search?searchTerm={quote_plus(query)}"
            
            results.append(SearchResultItem(
                title=f"{mfr['name']} Technical Datasheet: {query}",
                authors=mfr["name"],
                year=None,
                identifier=f"{mfr['name'][:3].upper()}-{clean_part}",
                source_name=f"{mfr['name']} Public Technical Docs",
                source_category=self.category,
                url=landing_url,
                download_url=doc_url,
                abstract=(
                    f"Official engineering specifications, pinout, electrical characteristics, "
                    f"thermal limits, and operating ranges published by {mfr['name']} for {query}."
                ),
                open_access=True,
                license="Manufacturer Technical Documentation (Public Access)",
                metadata={
                    "manufacturer": mfr["name"],
                    "document_type": "Component Datasheet",
                    "part_query": clean_part
                }
            ))
            if len(results) >= limit:
                break
                
        # 2. Query public component catalog index (AllDataSheet public metadata search)
        try:
            with self.get_client() as client:
                search_url = f"https://www.alldatasheet.com/view.jsp?Searchword={quote_plus(query)}"
                resp = client.get(search_url)
                if resp.status_code == 200:
                    import re
                    # Extract datasheet links: /datasheet-pdf/pdf/...
                    pdf_matches = list(set(re.findall(r'/datasheet-pdf/pdf/[0-9]+/[A-Z0-9_\-]+/([A-Z0-9_\-]+)\.html', resp.text)))
                    for match in pdf_matches[:min(limit, 5)]:
                        results.append(SearchResultItem(
                            title=f"Datasheet Specification: {match}",
                            authors="Component Manufacturer",
                            year=None,
                            identifier=match,
                            source_name="Public Datasheet Directory",
                            source_category=self.category,
                            url=f"https://www.alldatasheet.com/datasheet-pdf/pdf/{match}.html",
                            download_url=f"https://pdf1.alldatasheet.com/datasheet-pdf/view/{match}.pdf",
                            abstract=f"Comprehensive electronic component datasheet covering electrical ratings, maximum tolerances, and packaging for {match}.",
                            open_access=True,
                            license="Public Manufacturer Datasheet",
                            metadata={"part_number": match}
                        ))
        except Exception as e:
            logger.warning(f"[{self.name}] Public index search failed: {e}")
            
        return results[:limit]

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get("https://www.ti.com")
                return {"status": "ACTIVE" if resp.status_code in [200, 301, 302] else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}
