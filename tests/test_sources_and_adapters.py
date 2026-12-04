"""Tests for all 5 universal source categories and query planning."""

import pytest
from app.sources.base import SourceCategory
from app.sources.registry import source_registry
from app.sources.universal_discovery import discovery_engine


def test_source_registry_registration():
    adapters = source_registry.list_adapters()
    assert len(adapters) >= 12
    
    cat1 = source_registry.list_adapters(SourceCategory.CATEGORY_1_PAPERS)
    cat2 = source_registry.list_adapters(SourceCategory.CATEGORY_2_PATENTS)
    cat3 = source_registry.list_adapters(SourceCategory.CATEGORY_3_DATASHEETS)
    cat4 = source_registry.list_adapters(SourceCategory.CATEGORY_4_REPORTS)
    cat5 = source_registry.list_adapters(SourceCategory.CATEGORY_5_SCIENTIFIC)

    assert len(cat1) >= 4  # OpenAlex, Crossref, arXiv, Semantic Scholar, Europe PMC
    assert len(cat2) >= 3  # PatentsView, Google Patents, WIPO
    assert len(cat3) >= 1  # Component Datasheets
    assert len(cat4) >= 3  # NASA, OSTI, NIST
    assert len(cat5) >= 3  # PubChem, NIST Constants, Materials Project


def test_query_planner_generation():
    plan = discovery_engine.plan_query("LED Television GaN thermal dissipation")
    assert plan.original_query == "LED Television GaN thermal dissipation"
    assert len(plan.primary_search_terms) >= 1
    assert any("GaN" in m for m in plan.material_terms)
    assert any("Heat Sink" in c or "LED" in c for c in plan.component_terms)
    assert any("Joule" in p or "Electroluminescence" in p for p in plan.principle_terms)
    assert any("Fourier" in m or "Shockley" in m for m in plan.mathematical_terms)


def test_materials_project_adapter():
    mp = source_registry.get_adapter("Materials Project Open Data")
    assert mp is not None
    results = mp.search("GaN", limit=2)
    assert len(results) >= 1
    item = results[0]
    assert "Gallium Nitride" in item.title or "GaN" in item.title
    assert item.open_access is True


def test_nist_constants_adapter():
    nist = source_registry.get_adapter("NIST Fundamental Physical Constants")
    assert nist is not None
    results = nist.search("Planck", limit=2)
    assert len(results) >= 1
    assert "Planck constant" in results[0].title
    assert results[0].metadata["value"] == "6.62607015e-34"

