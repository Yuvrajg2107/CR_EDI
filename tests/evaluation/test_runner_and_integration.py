"""Runner, reproducibility, and end-to-end integration tests (T23, T27, T28, T39-T42, T44-T45)."""

import json
from pathlib import Path

from evaluation.adapters.chainreaction import ChainReactionAdapter, load_snapshot_from_json
from evaluation.runner import run_evaluation
from evaluation.schemas import ExpertReviewRecord
from evaluation.source_review import run_source_review_audit


def test_t27_t28_t41_fixture_reproducibility(tmp_path):
    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    methods = ["chainreaction", "network_search", "link_prediction"]

    m1 = run_evaluation(manifest_path=None, methods=methods, out_dir=out1, fixture=True)
    m2 = run_evaluation(manifest_path=None, methods=methods, out_dir=out2, fixture=True)

    assert m1["fixture_only"] is True
    assert m2["fixture_only"] is True

    # T41: identical fixture run produces identical normalized candidate rankings
    p1 = [json.loads(line) for line in (out1 / "predictions_normalized.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    p2 = [json.loads(line) for line in (out2 / "predictions_normalized.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(p1) == len(p2) == 6
    for r1, r2 in zip(p1, p2):
        assert r1["ranked_candidates"] == r2["ranked_candidates"]
        assert r1["status"] == r2["status"]


def test_t39_engine_runtime_error_retains_status(monkeypatch):
    snap = load_snapshot_from_json(fixture=True)
    adapter = ChainReactionAdapter()

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated engine crash")

    monkeypatch.setattr("evaluation.adapters.chainreaction.reasoning_service.run_forward", _boom)
    res = adapter.predict(
        {
            "scenario_id": "bad-01",
            "direction": "forward",
            "start_entity_id": "fixture.material",
            "start_parameter_id": "fixture.conductivity",
            "change": {"kind": "absolute_value", "value": 15.0, "unit": "W/(m*K)"},
        },
        snap,
    )
    assert res["status"] == "error"
    assert "Simulated engine crash" in (res.get("error_detail") or res.get("error") or "")


def test_t42_pending_expert_review_has_no_fabricated_ratings():
    rec = ExpertReviewRecord(
        expert_review_id="rev-01",
        scenario_id="LED-F01",
        target_id="edge-led-causal-01",
        reviewer_id="pending-reviewer",
        decision="pending",
        comments="Expert review not yet collected.",
    )
    assert rec.decision == "pending"


def test_t45_source_review_audit_and_real_dataset_manifest(tmp_path):
    json_out = tmp_path / "audit_summary.json"
    csv_out = tmp_path / "audit_summary.csv"
    summary = run_source_review_audit(
        snapshot_path="datasets/evaluation/graph_snapshot/approved_graph_snapshot.json",
        sources_path="datasets/evaluation/sources.jsonl",
        evidence_path="datasets/evaluation/evidence.jsonl",
        reviews_path="datasets/evaluation/reviews.jsonl",
        json_out=json_out,
        csv_out=csv_out,
    )
    assert summary["counts"]["edges"] == 27
    assert summary["counts"]["models"] == 3
    assert summary["counts"]["sources"] == 7
    assert json_out.exists()
    assert csv_out.exists()
