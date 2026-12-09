"""Evaluation manifest loader and integrity validator."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

from app.reasoning.fixtures import build_synthetic_conduction_snapshot
from app.reasoning.repository_adapter import KnowledgeSnapshot
from evaluation.adapters.chainreaction import load_snapshot_from_json, strip_reference_fields

VALID_SPLITS = frozenset({"train", "dev", "val", "test", "eval", "holdout", "fixture"})


class ManifestValidationError(ValueError):
    """Raised when an evaluation manifest or its referenced artifacts fail validation."""


@dataclass
class ManifestBundle:
    manifest_path: Optional[Path]
    manifest: Dict[str, Any]
    scenarios: List[Dict[str, Any]]
    k_values: List[int]
    snapshot_id: str
    snapshot_path: Optional[Path]
    candidate_universe: Optional[Set[str]]


def compute_file_sha256(path: Union[str, Path]) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_relative_path(base_dir: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    rel = base_dir / p
    if rel.exists():
        return rel
    return Path(raw_path)


def _load_scenarios_file(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise ManifestValidationError(f"Scenarios file not found: {path}")
    if path.suffix.lower() == ".jsonl":
        rows: List[Dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("scenarios"), list):
        return data["scenarios"]
    raise ManifestValidationError(f"Unsupported scenarios format in {path}")


def _load_candidate_universe(base_dir: Path, manifest: Dict[str, Any]) -> Optional[Set[str]]:
    if "candidate_universe" in manifest and isinstance(manifest["candidate_universe"], list):
        raw = [str(x) for x in manifest["candidate_universe"]]
        if len(raw) != len(set(raw)):
            raise ManifestValidationError("Duplicate IDs found in manifest.candidate_universe")
        return set(raw)

    cu_path_raw = manifest.get("candidate_universe_path")
    if not cu_path_raw:
        return None
    cu_path = _resolve_relative_path(base_dir, str(cu_path_raw))
    if not cu_path.exists():
        raise ManifestValidationError(f"Candidate universe file not found: {cu_path}")

    ids: List[str] = []
    if cu_path.suffix.lower() == ".jsonl":
        with cu_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if isinstance(row, str):
                    ids.append(row)
                elif isinstance(row, dict):
                    cid = row.get("candidate_id") or row.get("entity_id") or row.get("id")
                    if not cid:
                        raise ManifestValidationError(f"Candidate universe row missing id: {row}")
                    ids.append(str(cid))
    else:
        data = json.loads(cu_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for row in data:
                if isinstance(row, str):
                    ids.append(row)
                elif isinstance(row, dict):
                    cid = row.get("candidate_id") or row.get("entity_id") or row.get("id")
                    if not cid:
                        raise ManifestValidationError(f"Candidate universe row missing id: {row}")
                    ids.append(str(cid))
        else:
            raise ManifestValidationError(f"Unsupported candidate universe format in {cu_path}")

    if len(ids) != len(set(ids)):
        raise ManifestValidationError(f"Duplicate candidate IDs in {cu_path}")
    return set(ids)


def load_and_validate_manifest(manifest_path: Union[str, Path]) -> ManifestBundle:
    """Load and validate an evaluation manifest JSON file (T38, T43)."""
    m_path = Path(manifest_path)
    if not m_path.exists():
        raise ManifestValidationError(f"Manifest file not found: {m_path}")

    manifest = json.loads(m_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ManifestValidationError("Manifest root must be a JSON object.")

    base_dir = m_path.parent

    # 1. Validate K values > 0
    k_values = manifest.get("k_values")
    if not isinstance(k_values, list) or not k_values:
        raise ManifestValidationError("Manifest must define a non-empty list of positive integer k_values.")
    validated_k: List[int] = []
    for k in k_values:
        if not isinstance(k, int) or isinstance(k, bool) or k <= 0:
            raise ManifestValidationError(f"All k_values must be integers > 0; got {k!r}")
        validated_k.append(k)

    # 2. Validate snapshot SHA-256 and snapshot_id
    expected_snapshot_id = str(manifest.get("snapshot_id") or "")
    if not expected_snapshot_id:
        raise ManifestValidationError("Manifest must specify snapshot_id.")

    snapshot_path: Optional[Path] = None
    raw_snap_path = manifest.get("snapshot_path") or (manifest.get("files") or {}).get("graph_snapshot")
    if raw_snap_path:
        snapshot_path = _resolve_relative_path(base_dir, str(raw_snap_path))
        if not snapshot_path.exists():
            raise ManifestValidationError(f"Snapshot file not found: {snapshot_path}")
        expected_sha = manifest.get("snapshot_sha256")
        if expected_sha:
            actual_sha = compute_file_sha256(snapshot_path)
            if actual_sha.lower() != str(expected_sha).lower():
                raise ManifestValidationError(
                    f"Snapshot SHA-256 mismatch: expected={expected_sha}, actual={actual_sha}"
                )
        try:
            load_snapshot_from_json(snapshot_path, expected_snapshot_id=expected_snapshot_id)
        except Exception as exc:
            raise ManifestValidationError(f"Snapshot validation failed: {exc}") from exc

    # 3. Load scenarios & verify uniqueness + splits
    files_map = manifest.get("files") or {}
    if isinstance(manifest.get("scenarios"), list):
        scenarios = [dict(s) for s in manifest["scenarios"]]
    elif manifest.get("scenarios_path"):
        scen_path = _resolve_relative_path(base_dir, str(manifest["scenarios_path"]))
        scenarios = _load_scenarios_file(scen_path)
    elif files_map.get("scenarios_dev") or files_map.get("scenarios_test"):
        scenarios = []
        for split_key, file_key in (("dev", "scenarios_dev"), ("test", "scenarios_test")):
            if files_map.get(file_key):
                s_path = _resolve_relative_path(base_dir, str(files_map[file_key]))
                for row in _load_scenarios_file(s_path):
                    row.setdefault("split", split_key)
                    scenarios.append(row)
    else:
        raise ManifestValidationError("Manifest must provide scenarios_path or inline scenarios.")

    if not scenarios:
        raise ManifestValidationError("Manifest scenarios list is empty.")

    allowed_splits = set(manifest.get("allowed_splits") or VALID_SPLITS)
    seen_ids: Set[str] = set()
    clean_scenarios: List[Dict[str, Any]] = []
    for idx, scen in enumerate(scenarios):
        if not isinstance(scen, dict):
            raise ManifestValidationError(f"Scenario at index {idx} must be a JSON object.")
        sid = scen.get("scenario_id")
        if not sid or not isinstance(sid, str):
            raise ManifestValidationError(f"Scenario at index {idx} missing valid string scenario_id.")
        if sid in seen_ids:
            raise ManifestValidationError(f"Duplicate scenario_id detected: {sid!r}")
        seen_ids.add(sid)

        split = scen.get("split")
        if not split or not isinstance(split, str) or split not in allowed_splits:
            raise ManifestValidationError(
                f"Scenario {sid!r} has invalid split={split!r}; allowed={sorted(allowed_splits)}"
            )

        scen_snap = scen.get("graph_snapshot_id") or scen.get("snapshot_id")
        if scen_snap and scen_snap != expected_snapshot_id:
            raise ManifestValidationError(
                f"Scenario {sid!r} snapshot_id={scen_snap!r} != manifest snapshot_id={expected_snapshot_id!r}"
            )

        clean_scenarios.append(strip_reference_fields(scen))

    # 4. Candidate universe consistency
    candidate_universe = _load_candidate_universe(base_dir, manifest)
    if candidate_universe is not None:
        for scen in clean_scenarios:
            cids = scen.get("candidate_ids")
            if isinstance(cids, list):
                unknown = [str(c) for c in cids if str(c) not in candidate_universe]
                if unknown:
                    raise ManifestValidationError(
                        f"Scenario {scen['scenario_id']!r} references candidate_ids outside universe: {unknown}"
                    )

    return ManifestBundle(
        manifest_path=m_path,
        manifest=manifest,
        scenarios=clean_scenarios,
        k_values=sorted(set(validated_k)),
        snapshot_id=expected_snapshot_id,
        snapshot_path=snapshot_path,
        candidate_universe=candidate_universe,
    )


def build_fixture_manifest_bundle() -> ManifestBundle:
    """Build an in-memory ManifestBundle backed by the synthetic conduction fixture."""
    snap: KnowledgeSnapshot = build_synthetic_conduction_snapshot()
    scenarios = [
        {
            "scenario_id": "fixture-forward-1",
            "split": "fixture",
            "direction": "forward",
            "graph_snapshot_id": snap.snapshot_id,
            "start_entity_id": "fixture.material",
            "start_parameter_id": "fixture.conductivity",
            "change": {"kind": "absolute_value", "value": 200.0, "unit": "W/(m*K)"},
            "baseline": {
                "fixture.conductivity": {"value": 100.0, "unit": "W/(m*K)"},
                "fixture.area": {"value": 0.01, "unit": "m^2"},
                "fixture.temperature_difference": {"value": 50.0, "unit": "K"},
                "fixture.thickness": {"value": 0.02, "unit": "m"},
            },
            "context": {
                "steady_state": True,
                "one_dimensional": True,
                "constant_conductivity": True,
                "negligible_contact_resistance": True,
            },
            "max_hops": 4,
            "max_paths": 5,
        },
        {
            "scenario_id": "fixture-backward-1",
            "split": "fixture",
            "direction": "backward",
            "graph_snapshot_id": snap.snapshot_id,
            "target": {
                "entity_id": "fixture.component",
                "parameter_id": "fixture.heat_flow",
                "operator": ">=",
                "value": 5000.0,
                "unit": "W",
            },
            "adjustable_parameters": ["fixture.conductivity"],
            "fixed_values": {
                "fixture.area": {"value": 0.01, "unit": "m^2"},
                "fixture.temperature_difference": {"value": 50.0, "unit": "K"},
                "fixture.thickness": {"value": 0.02, "unit": "m"},
            },
            "context": {
                "steady_state": True,
                "one_dimensional": True,
                "constant_conductivity": True,
                "negligible_contact_resistance": True,
            },
            "max_hops": 4,
            "max_paths": 5,
        },
    ]
    return ManifestBundle(
        manifest_path=None,
        manifest={
            "manifest_version": "1.0",
            "fixture_only": True,
            "snapshot_id": snap.snapshot_id,
            "k_values": [1, 3],
        },
        scenarios=scenarios,
        k_values=[1, 3],
        snapshot_id=snap.snapshot_id,
        snapshot_path=None,
        candidate_universe=set(snap.entities_by_id.keys()),
    )
