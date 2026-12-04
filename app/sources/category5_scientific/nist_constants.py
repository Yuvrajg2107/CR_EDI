"""NIST Fundamental Physical Constants & Standard Values Adapter."""

from typing import List, Dict, Any
from app.sources.base import BaseSourceAdapter, SearchResultItem, SourceCategory
from app.core.logging_config import logger


class NistConstantsAdapter(BaseSourceAdapter):
    """Adapter for NIST Reference on Constants, Units, and Uncertainty (CODATA Internationally Recommended Values)."""
    
    # Authoritative standard physical constants for Layer 5 & 6 modeling
    KNOWN_CONSTANTS = [
        {"name": "Speed of light in vacuum", "symbol": "c", "value": "299792458", "unit": "m s^-1", "uncertainty": "exact"},
        {"name": "Planck constant", "symbol": "h", "value": "6.62607015e-34", "unit": "J s", "uncertainty": "exact"},
        {"name": "Reduced Planck constant", "symbol": "hbar", "value": "1.054571817e-34", "unit": "J s", "uncertainty": "exact"},
        {"name": "Boltzmann constant", "symbol": "k_B", "value": "1.380649e-23", "unit": "J K^-1", "uncertainty": "exact"},
        {"name": "Elementary charge", "symbol": "e", "value": "1.602176634e-19", "unit": "C", "uncertainty": "exact"},
        {"name": "Stefan-Boltzmann constant", "symbol": "sigma", "value": "5.670374419e-8", "unit": "W m^-2 K^-4", "uncertainty": "exact"},
        {"name": "Avogadro constant", "symbol": "N_A", "value": "6.02214076e23", "unit": "mol^-1", "uncertainty": "exact"},
        {"name": "Permittivity of vacuum", "symbol": "epsilon_0", "value": "8.8541878128e-12", "unit": "F m^-1", "uncertainty": "1.3e-21"},
        {"name": "Permeability of vacuum", "symbol": "mu_0", "value": "1.25663706212e-6", "unit": "N A^-2", "uncertainty": "1.9e-16"},
        {"name": "Electron rest mass", "symbol": "m_e", "value": "9.1093837015e-31", "unit": "kg", "uncertainty": "2.8e-40"},
    ]
    
    def __init__(self):
        super().__init__(
            name="NIST Fundamental Physical Constants",
            category=SourceCategory.CATEGORY_5_SCIENTIFIC,
            base_url="https://physics.nist.gov/cuu/Constants",
            rate_limit_rps=2.0,
            auth_required=False
        )

    def search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]:
        self._respect_rate_limit()
        results: List[SearchResultItem] = []
        q_lower = query.lower()
        
        matches = [
            c for c in self.KNOWN_CONSTANTS
            if q_lower in c["name"].lower() or q_lower in c["symbol"].lower() or any(term in q_lower for term in c["name"].lower().split())
        ]
        
        if not matches:
            # If no direct substring, match by general physics inquiry
            if any(k in q_lower for k in ["heat", "temperature", "thermal", "boltzmann"]):
                matches = [c for c in self.KNOWN_CONSTANTS if "k_B" in c["symbol"] or "Stefan" in c["name"]]
            elif any(k in q_lower for k in ["light", "electromagnetic", "optic", "photon"]):
                matches = [c for c in self.KNOWN_CONSTANTS if "c" == c["symbol"] or "Planck" in c["name"]]
            elif any(k in q_lower for k in ["electric", "charge", "current", "potential"]):
                matches = [c for c in self.KNOWN_CONSTANTS if "e" == c["symbol"] or "epsilon" in c["symbol"]]
            else:
                matches = self.KNOWN_CONSTANTS[:3]

        for c in matches[:limit]:
            results.append(SearchResultItem(
                title=f"NIST Standard Constant: {c['name']} ({c['symbol']})",
                authors="CODATA Committee on Data of the International Science Council / NIST",
                year=2024,
                identifier=f"NIST-CODATA:{c['symbol']}",
                source_name=self.name,
                source_category=self.category,
                url=f"https://physics.nist.gov/cgi-bin/cuu/Value?{c['symbol']}",
                download_url=None,
                abstract=(
                    f"Governing physical constant {c['name']} ({c['symbol']}) = {c['value']} {c['unit']} "
                    f"[Standard Uncertainty: {c['uncertainty']}]. Internationally recommended CODATA value "
                    f"governing physical mechanisms in engineering equations and Layer 6 models."
                ),
                open_access=True,
                license="NIST CODATA Public Domain",
                metadata={"constant_name": c["name"], "symbol": c["symbol"], "value": c["value"], "unit": c["unit"]}
            ))
            
        return results

    def check_health(self) -> Dict[str, Any]:
        return {"status": "ACTIVE", "constants_indexed": len(self.KNOWN_CONSTANTS)}

