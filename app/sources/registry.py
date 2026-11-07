"""Source Registry Manager managing adapters across all Five Universal Categories."""

from typing import Dict, List, Optional, Any
from app.sources.base import BaseSourceAdapter, SourceCategory
from app.sources.category1_papers.openalex import OpenAlexAdapter
from app.sources.category1_papers.crossref import CrossrefAdapter
from app.sources.category1_papers.arxiv import ArxivAdapter
from app.sources.category1_papers.semanticscholar import SemanticScholarAdapter
from app.sources.category1_papers.europe_pmc import EuropePMCAdapter
from app.sources.category2_patents.patentsview import PatentsViewAdapter
from app.sources.category2_patents.google_patents import GooglePatentsAdapter
from app.sources.category2_patents.wipo_patentscope import WipoPatentscopeAdapter
from app.sources.category3_datasheets.datasheet_finder import ComponentDatasheetAdapter
from app.sources.category4_reports.nasa_ntrs import NasaNtrsAdapter
from app.sources.category4_reports.osti_gov import OstiGovAdapter
from app.sources.category4_reports.nist_reports import NistReportsAdapter
from app.sources.category5_scientific.pubchem import PubChemAdapter
from app.sources.category5_scientific.nist_constants import NistConstantsAdapter
from app.sources.category5_scientific.materials_project import MaterialsProjectAdapter
from app.core.logging_config import logger


class SourceRegistry:
    """Central registry and lifecycle manager for all public source adapters."""
    
    def __init__(self):
        self._adapters: Dict[str, BaseSourceAdapter] = {}
        self._register_default_adapters()

    def _register_default_adapters(self):
        default_list = [
            # Category 1: Research Papers & Publications
            OpenAlexAdapter(),
            CrossrefAdapter(),
            ArxivAdapter(),
            SemanticScholarAdapter(),
            EuropePMCAdapter(),
            
            # Category 2: Patents & IP
            PatentsViewAdapter(),
            GooglePatentsAdapter(),
            WipoPatentscopeAdapter(),
            
            # Category 3: Product Specifications & Datasheets
            ComponentDatasheetAdapter(),
            
            # Category 4: Engineering Documents & Technical Reports
            NasaNtrsAdapter(),
            OstiGovAdapter(),
            NistReportsAdapter(),
            
            # Category 5: Scientific & Material Resources
            PubChemAdapter(),
            NistConstantsAdapter(),
            MaterialsProjectAdapter(),
        ]
        for adapter in default_list:
            self.register(adapter)

    def register(self, adapter: BaseSourceAdapter):
        """Register a new source adapter into the system."""
        self._adapters[adapter.name] = adapter
        logger.info(f"Registered source adapter: {adapter.name} ({adapter.category.value})")

    def get_adapter(self, name: str) -> Optional[BaseSourceAdapter]:
        return self._adapters.get(name)

    def list_adapters(self, category: Optional[SourceCategory] = None) -> List[BaseSourceAdapter]:
        if category:
            return [a for a in self._adapters.values() if a.category == category]
        return list(self._adapters.values())

    def get_all_status(self) -> List[Dict[str, Any]]:
        """Return operational status summary of all adapters."""
        status_list = []
        for name, adapter in self._adapters.items():
            status_list.append({
                "source_name": name,
                "category": adapter.category.value,
                "base_url": adapter.base_url,
                "auth_required": adapter.auth_required,
                "free_tier": True,
                "rate_limit_delay": adapter.rate_limit_delay,
            })
        return status_list


# Global registry singleton
source_registry = SourceRegistry()
