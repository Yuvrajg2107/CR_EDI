"""PubChem Open REST API Adapter (Free, Public Scientific Compound & Material Database)."""

from typing import List, Dict, Any
from urllib.parse import quote
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class PubChemAdapter(BaseSourceAdapter):
    """Adapter for PubChem PUG-REST API."""
    
    def __init__(self):
        super().__init__(
            name="PubChem",
            category=SourceCategory.CATEGORY_5_SCIENTIFIC,
            base_url="https://pubchem.ncbi.nlm.nih.gov/rest/pug",
            rate_limit_rps=2.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        try:
            with self.get_client() as client:
                encoded = quote(query)
                # First find compound CID
                cid_url = f"{self.base_url}/compound/name/{encoded}/cids/JSON"
                resp = client.get(cid_url)
                if resp.status_code == 200:
                    cids = resp.json().get("IdentifierList", {}).get("CID", [])
                    for cid in cids[:min(limit, 5)]:
                        # Fetch property details
                        prop_url = f"{self.base_url}/compound/cid/{cid}/property/MolecularFormula,MolecularWeight,IUPACName,CanonicalSMILES/JSON"
                        p_resp = client.get(prop_url)
                        if p_resp.status_code == 200:
                            props = p_resp.json().get("PropertyTable", {}).get("Properties", [{}])[0]
                            formula = props.get("MolecularFormula", "")
                            mw = props.get("MolecularWeight", "")
                            iupac = props.get("IUPACName", query)
                            smiles = props.get("CanonicalSMILES") or props.get("ConnectivitySMILES", "")
                            
                            results.append(SearchResultItem(
                                title=f"Chemical Material: {query.title()} ({formula})",
                                authors="National Center for Biotechnology Information (NCBI)",
                                year=None,
                                identifier=f"PubChem-CID:{cid}",
                                source_name=self.name,
                                source_category=self.category,
                                url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
                                download_url=None,
                                abstract=(
                                    f"IUPAC Name: {iupac}. Molecular Formula: {formula}. "
                                    f"Molecular Weight: {mw} g/mol. Structure: {smiles}. "
                                    f"Verified chemical structure and properties from NCBI PubChem database."
                                ),
                                open_access=True,
                                license="Public Scientific Database (NLM/NIH Public Domain)",
                                metadata={
                                    "CID": cid,
                                    "formula": formula,
                                    "molecular_weight": mw,
                                    "smiles": smiles
                                }
                            ))
        except Exception as e:
            logger.warning(f"[{self.name}] Search failed: {e}")
        return results

    def check_health(self) -> Dict[str, Any]:
        try:
            with self.get_client() as client:
                resp = client.get(f"{self.base_url}/compound/name/silicon/cids/JSON")
                return {"status": "ACTIVE" if resp.status_code == 200 else "DEGRADED", "code": resp.status_code}
        except Exception as e:
            return {"status": "OFFLINE", "error": str(e)}
