"""Schema and governance validation tests (T01-T10, T37, T38, T43)."""

import pytest

from evaluation.manifest import ManifestValidationError, load_and_validate_manifest
from evaluation.schemas import (
    DuplicateIDError,
    ScenarioRecord,
    strip_reference_fields,
    validate_evidence_links,
    validate_layer,
    validate_no_fixture_leakage,
    validate_review_state,
    validate_schema_version,
    validate_source_dedup,
    validate_unique_ids,
)


def test_t01_valid_scenario_accepted():
    scen = ScenarioRecord(
        scenario_id="valid-01",
        direction="forward",
        task_family="known_chain_reconstruction",
        domain="thermal_conduction",
        start_entity_id="ent.1",
        start_parameter_id="param.1",
        change={"kind": "absolute_value", "value": 10.0, "unit": "W"},
        fixture_only=True,
    )
    assert scen.scenario_id == "valid-01"
    assert scen.direction == "forward"


def test_t02_duplicate_id_rejected():
    with pytest.raises(DuplicateIDError):
        validate_unique_ids([{"id": "x1"}, {"id": "x1"}], "id", raise_on_error=True)
    errors = validate_unique_ids([{"id": "x1"}, {"id": "x1"}], "id", raise_on_error=False)
    assert errors and "Duplicate" in errors[0]


def test_t03_missing_source_or_evidence_rejected():
    claims = [{"claim_id": "c1", "evidence_ids": ["ev-missing"], "review_status": "APPROVED"}]
    res = validate_evidence_links(claims, evidence_map={}, sources_map={})
    assert res["errors"]


def test_t04_invalid_layer_or_review_state_rejected():
    with pytest.raises(ValueError):
        validate_layer("Layer 99: Unknown")
    with pytest.raises(ValueError):
        validate_review_state("MAGICALLY_APPROVED")


def test_t05_t06_duplicate_source_hash_and_patent_family_grouping():
    sources = [
        {"source_id": "s1", "content_sha256": "abc123", "patent_family_id": "FAM-1"},
        {"source_id": "s2", "content_sha256": "abc123", "patent_family_id": "FAM-1"},
    ]
    res = validate_source_dedup(sources)
    assert len(res["duplicate_sha256"]) == 1
    assert "FAM-1" in res["patent_family_groups"]
    assert res["patent_family_groups"]["FAM-1"] == ["s1", "s2"]


def test_t07_t08_t09_t10_governance_rules():
    sources_map = {"s1": {"source_id": "s1"}}
    evidence_map = {
        "ev1": {"evidence_id": "ev1", "source_id": "s1", "validation_status": "passage_verified"},
        "ev2": {"evidence_id": "ev2", "source_id": "s1", "validation_status": "conflicting"},
    }
    # T07: verified passage alone cannot approve causal edge
    c_t07 = [{"claim_id": "c7", "evidence_ids": ["ev1"], "review_state": "approved", "is_causal": True}]
    assert validate_evidence_links(c_t07, evidence_map, sources_map)["errors"]

    # T08: conflicting evidence without resolution
    c_t08 = [{"claim_id": "c8", "evidence_ids": ["ev2"], "review_state": "approved", "is_causal": True}]
    assert validate_evidence_links(c_t08, evidence_map, sources_map)["unresolved_conflicts"]

    # T09: expert approval without review record
    c_t09 = [{"claim_id": "c9", "evidence_ids": ["ev1"], "review_state": "expert_approved", "is_causal": True}]
    assert validate_evidence_links(c_t09, evidence_map, sources_map, reviews=[])["errors"]

    # T10: unapproved edge in approved export
    c_t10 = [{"claim_id": "c10", "evidence_ids": ["ev1"], "review_state": "candidate"}]
    assert validate_evidence_links(c_t10, evidence_map, sources_map, approved_export=True)["errors"]


def test_t37_strip_reference_fields():
    raw = {
        "scenario_id": "s1",
        "direction": "forward",
        "relevant_ids": ["a", "b"],
        "reference_paths": [["a", "b"]],
        "expected_quantitative": [{"value": 10}],
    }
    cleaned = strip_reference_fields(raw)
    assert "relevant_ids" not in cleaned
    assert "reference_paths" not in cleaned
    assert "expected_quantitative" not in cleaned
    assert cleaned["scenario_id"] == "s1"


def test_t38_mismatched_snapshot_fails_manifest(tmp_path):
    bad_manifest = tmp_path / "manifest.json"
    bad_manifest.write_text(
        '{"snapshot_id": "wrong-snap", "snapshot_path": "snap.json", "k_values": [1, 3], "scenarios": [{"scenario_id": "s1", "split": "dev"}]}',
        encoding="utf-8",
    )
    (tmp_path / "snap.json").write_text('{"snapshot_id": "actual-snap", "entities": [], "edges": [], "models": []}', encoding="utf-8")
    with pytest.raises(ManifestValidationError):
        load_and_validate_manifest(bad_manifest)


def test_t43_schema_and_fixture_leakage():
    assert validate_schema_version({"schema_version": "1.0"}) == "1.0"
    with pytest.raises(Exception):
        validate_no_fixture_leakage([{"scenario_id": "s1", "fixture_only": True}], expected_fixture_only=False)
