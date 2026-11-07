"""Tests for Gemini client, quota monitor, and engineering extraction."""

import pytest
from app.extraction.gemini_client import gemini_client, GeminiQuotaTracker
from app.models.schemas import EngineeringLayer, ControlledPredicate


def test_quota_tracker():
    tracker = GeminiQuotaTracker(daily_limit=5)
    for _ in range(5):
        assert tracker.check_and_increment() is True
    assert tracker.check_and_increment() is False
    status = tracker.get_status()
    assert status["is_paused"] is True
    assert status["remaining"] == 0


def test_heuristic_extraction():
    text = (
        "In modern LED Television architectures, the Power Management Subsystem regulates DC voltage. "
        "A Power MOSFET switch fabricated from Gallium Nitride (GaN) dissipates heat to an Aluminium Heat Sink. "
        "The operation is governed by Joule heating and Fourier Law of Thermal Conduction."
    )
    result = gemini_client.extract_knowledge(
        title="LED Television Power & Thermal Architecture",
        content=text,
        category="Research Paper"
    )

    assert result is not None
    assert len(result.entities) >= 4
    
    layer_names = [e.layer.value for e in result.entities]
    assert any("Layer 1: Product" in l for l in layer_names)
    assert any("Layer 2: Subsystem" in l for l in layer_names)
    assert any("Layer 3: Component" in l for l in layer_names)
    assert any("Layer 4: Material" in l for l in layer_names)

    # Check relationships
    assert len(result.relationships) >= 2
    predicates = [r.predicate.value for r in result.relationships]
    assert any(p in [ControlledPredicate.CONTAINS.value, ControlledPredicate.MADE_OF.value] for p in predicates)

    # Check mathematical model
    assert len(result.mathematical_models) >= 1
    assert "Fourier" in result.mathematical_models[0].model_name or "Shockley" in result.mathematical_models[0].model_name
