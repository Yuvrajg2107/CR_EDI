"""Source Registry Manager and Capability Registry across the Five Universal Categories."""

from typing import Any, Dict, List, Optional
from app.core.logging_config import logger
from app.sources.base import BaseSourceAdapter, SourceCategory
from app.sources.category1_papers.arxiv import ArxivAdapter
from app.sources.category1_papers.crossref import CrossrefAdapter
from app.sources.category1_papers.europe_pmc import EuropePMCAdapter
from app.sources.category1_papers.openalex import OpenAlexAdapter
from app.sources.category1_papers.semanticscholar import SemanticScholarAdapter
from app.sources.category2_patents.google_patents import GooglePatentsAdapter
from app.sources.category2_patents.patentsview import PatentsViewAdapter
from app.sources.category2_patents.wipo_patentscope import WipoPatentscopeAdapter
from app.sources.category3_datasheets.datasheet_finder import ComponentDatasheetAdapter
from app.sources.category4_reports.nasa_ntrs import NasaNtrsAdapter
from app.sources.category4_reports.nist_reports import NistReportsAdapter
from app.sources.category4_reports.osti_gov import OstiGovAdapter
from app.sources.category5_scientific.materials_project import MaterialsProjectAdapter
from app.sources.category5_scientific.nist_constants import NistConstantsAdapter
from app.sources.category5_scientific.pubchem import PubChemAdapter


class SourceRegistry:
    """Central registry and capability tracker for all public engineering source adapters."""

    def __init__(self):
        self._adapters: Dict[str, BaseSourceAdapter] = {}
        self._register_default_adapters()

    def _register_default_adapters(self):
        default_list = [
            OpenAlexAdapter(),
            CrossrefAdapter(),
            ArxivAdapter(),
            SemanticScholarAdapter(),
            EuropePMCAdapter(),
            PatentsViewAdapter(),
            GooglePatentsAdapter(),
            WipoPatentscopeAdapter(),
            ComponentDatasheetAdapter(),
            NasaNtrsAdapter(),
            OstiGovAdapter(),
            NistReportsAdapter(),
            PubChemAdapter(),
            NistConstantsAdapter(),
            MaterialsProjectAdapter(),
        ]
        for adapter in default_list:
            self.register(adapter)

    def register(self, adapter: BaseSourceAdapter):
        self._adapters[adapter.name] = adapter
        logger.info(f"Registered source adapter: {adapter.name} ({adapter.category.value})")

    def get_adapter(self, name: str) -> Optional[BaseSourceAdapter]:
        return self._adapters.get(name)

    def list_adapters(self, category: Optional[SourceCategory] = None) -> List[BaseSourceAdapter]:
        if category:
            return [a for a in self._adapters.values() if a.category == category]
        return list(self._adapters.values())

    def get_capability_registry(self) -> List[Dict[str, Any]]:
        """Return full capability registry showing availability, full-text vs metadata-only, and rate limits."""
        return [adapter.get_capability_profile() for adapter in self._adapters.values()]

    def get_all_status(self) -> List[Dict[str, Any]]:
        return self.get_capability_registry()


source_registry = SourceRegistry()
