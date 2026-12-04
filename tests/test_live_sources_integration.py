"""Live public API connectivity and integration tests for all 5 categories."""

import pytest
from app.sources.registry import source_registry
from app.sources.base import SourceCategory


def test_live_category1_arxiv():
    arxiv = source_registry.get_adapter("arXiv")
    assert arxiv is not None
    results = arxiv.search("gallium nitride", limit=2)
    assert len(results) >= 1
    assert "arxiv" in results[0].identifier.lower()


def test_live_category2_google_patents():
    gp = source_registry.get_adapter("Google Patents Public")
    assert gp is not None
    results = gp.search("LED backlight", limit=2)
    assert len(results) >= 1
    assert results[0].source_category == SourceCategory.CATEGORY_2_PATENTS


def test_live_category3_component_datasheets():
    ds = source_registry.get_adapter("Manufacturer Datasheet Portal")
    assert ds is not None
    results = ds.search("LM317", limit=2)
    assert len(results) >= 1
    assert any("Datasheet" in r.title for r in results)


def test_live_category4_nasa_ntrs():
    nasa = source_registry.get_adapter("NASA NTRS")
    assert nasa is not None
    results = nasa.search("thermal insulation", limit=2)
    assert len(results) >= 1
    assert "NASA" in results[0].source_name


def test_live_category5_pubchem():
    pubchem = source_registry.get_adapter("PubChem")
    assert pubchem is not None
    results = pubchem.search("gallium nitride", limit=2)
    assert len(results) >= 1
    assert "PubChem" in results[0].source_name

