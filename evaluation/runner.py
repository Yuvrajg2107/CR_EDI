"""Evaluation runner with strict label-leakage isolation and run-lock protection."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union
import uuid

from evaluation.adapters.chainreaction import ChainReactionAdapter, load_snapshot_from_json
from evaluation.adapters.normalize import normalize_output
from evaluation.baselines.link_prediction import LinkPredictionBaseline
from evaluation.baselines.network_search import NetworkSearchBaseline
from evaluation.baselines.patent_similarity import PatentSimilarityBaseline
from evaluation.manifest import (
    ManifestBundle,
    build_fixture_manifest_bundle,
    load_and_validate_manifest,
)

SUPPORTED_METHODS = ("chainreaction", "patent_similarity", "network_search", "link_prediction")


def _build_fixture_patent_baseline() -> PatentSimilarityBaseline:
    docs = [
        {
            "doc_id": "fixture-pat-1",
            "patent_family_id": "FAM-COND-1",
            "title": "High thermal conductivity conductive material for heat spreader",
            "abstract": "Synthetic conductive material improves steady state thermal conduction and heat flow.",
        },
        {
            "doc_id": "fixture-pat-2",
            "patent_family_id": "FAM-ASSY-1",
            "title": "Thermal assembly housing structural containment",
            "abstract": "Synthetic thermal assembly contains a heat spreader component.",
        },
    ]
    mappings = [
        {"patent_family_id": "FAM-COND-1", "candidate_id": "fixture.component"},
        {"patent_family_id": "FAM-ASSY-1", "candidate_id": "fixture.product"},
    ]
    return PatentSimilarityBaseline(corpus_docs=docs, candidate_mapping=mappings, corpus_version="fixture-v1")


def _resolve_manifest_rel(manifest_path: Optional[Path], raw_val: Optional[str]) -> Optional[Path]:
    if not raw_val:
        return None
    p = Path(raw_val)
    if p.is_absolute() or manifest_path is None:
        return p
    rel = manifest_path.parent / p
    return rel if rel.exists() else p


def run_evaluation(
    *,
    manifest_path: Optional[Union[str, Path]] = None,
    methods: Sequence[str],
    out_dir: Union[str, Path],
    fixture: bool = False,
    overwrite: bool = False,
    ranking_unit: Optional[str] = None,
    corpus_path: Optional[Union[str, Path]] = None,
    mapping_path: Optional[Union[str, Path]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Execute selected methods over manifest scenarios without loading reference judgments."""
    unknown = [m for m in methods if m not in SUPPORTED_METHODS]
    if unknown:
        raise ValueError(f"Unsupported method(s): {unknown}. Supported: {list(SUPPORTED_METHODS)}")
    if not methods:
        raise ValueError("At least one method must be selected.")

    out_path = Path(out_dir)
    run_manifest_file = out_path / "run_manifest.json"
    if run_manifest_file.exists():
        existing = json.loads(run_manifest_file.read_text(encoding="utf-8"))
        if existing.get("locked", True) and not overwrite:
            raise FileExistsError(
                f"Run directory {out_path} is locked (run_manifest.json exists). Pass --overwrite to replace."
            )

    out_path.mkdir(parents=True, exist_ok=True)

    if fixture:
        bundle: ManifestBundle = build_fixture_manifest_bundle()
        snapshot = load_snapshot_from_json(fixture=True, expected_snapshot_id=bundle.snapshot_id)
    else:
        if manifest_path is None:
            raise ValueError("manifest_path is required when fixture=False.")
        bundle = load_and_validate_manifest(manifest_path)
        snapshot = load_snapshot_from_json(
            bundle.snapshot_path,
            fixture=False,
            expected_snapshot_id=bundle.snapshot_id,
        )

    run_id = f"run-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
    cfg = dict(config or {})

    # Initialize requested adapters/baselines (never loading reference judgments)
    cr_adapter = ChainReactionAdapter() if "chainreaction" in methods else None
    ns_baseline = NetworkSearchBaseline() if "network_search" in methods else None
    lp_baseline = LinkPredictionBaseline() if "link_prediction" in methods else None

    ps_baseline: Optional[PatentSimilarityBaseline] = None
    if "patent_similarity" in methods:
        files_map = bundle.manifest.get("files") or {}
        c_rel = bundle.manifest.get("patent_corpus_path") or files_map.get("patent_corpus")
        m_rel = (
            bundle.manifest.get("candidate_mapping_path")
            or bundle.manifest.get("patent_mapping_path")
            or files_map.get("patent_candidate_mapping")
        )
        c_path = corpus_path or _resolve_manifest_rel(bundle.manifest_path, c_rel)
        m_path = mapping_path or _resolve_manifest_rel(bundle.manifest_path, m_rel)
        if c_path and m_path:
            ps_baseline = PatentSimilarityBaseline.from_paths(c_path, m_path)
        elif fixture:
            ps_baseline = _build_fixture_patent_baseline()
        else:
            ps_baseline = PatentSimilarityBaseline()

    raw_records: List[Dict[str, Any]] = []
    norm_records: List[Dict[str, Any]] = []

    for method_id in methods:
        for scenario in bundle.scenarios:
            method_cfg = dict(cfg.get(method_id) or cfg)
            if method_id == "chainreaction" and cr_adapter is not None:
                raw_out = cr_adapter.predict(scenario, snapshot, config=method_cfg)
            elif method_id == "network_search" and ns_baseline is not None:
                raw_out = ns_baseline.predict(scenario, snapshot, config=method_cfg)
            elif method_id == "link_prediction" and lp_baseline is not None:
                raw_out = lp_baseline.predict(scenario, snapshot, config=method_cfg)
            elif method_id == "patent_similarity" and ps_baseline is not None:
                raw_out = ps_baseline.predict(scenario, config=method_cfg)
            else:
                continue

            unit = ranking_unit or str(scenario.get("ranking_unit") or "entity")
            norm_out = normalize_output(
                raw_output=raw_out,
                method_id=method_id,
                run_id=run_id,
                scenario=scenario,
                ranking_unit=unit,
            )

            raw_records.append(
                {
                    "run_id": run_id,
                    "method_id": method_id,
                    "scenario_id": scenario["scenario_id"],
                    "raw_output": raw_out,
                }
            )
            norm_records.append(norm_out)

    raw_file = out_path / "predictions_raw.jsonl"
    norm_file = out_path / "predictions_normalized.jsonl"

    with raw_file.open("w", encoding="utf-8") as f:
        for rec in raw_records:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    with norm_file.open("w", encoding="utf-8") as f:
        for rec in norm_records:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    run_manifest = {
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "locked": True,
        "fixture_only": fixture,
        "manifest_path": str(bundle.manifest_path) if bundle.manifest_path else None,
        "snapshot_id": snapshot.snapshot_id,
        "k_values": bundle.k_values,
        "methods": list(methods),
        "scenario_count": len(bundle.scenarios),
        "prediction_count": len(norm_records),
        "label_leakage_isolated": True,
    }
    run_manifest_file.write_text(json.dumps(run_manifest, indent=2, sort_keys=True), encoding="utf-8")

    return run_manifest
