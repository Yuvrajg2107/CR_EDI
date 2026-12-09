"""ChainReaction evaluation adapter and isolated snapshot loader."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Union

from app.reasoning.contracts import (
    BackwardTargetSpec,
    ChangeRequest,
    MathematicalModelSpec,
    ParameterBound,
    QuantityValue,
    ReasoningBackwardRequest,
    ReasoningForwardRequest,
)
from app.reasoning.fixtures import build_synthetic_conduction_snapshot
from app.reasoning.repository_adapter import (
    KnowledgeSnapshot,
    SnapshotEdge,
    compute_snapshot_id,
)
from app.reasoning.service import reasoning_service

REFERENCE_FIELDS = frozenset(
    {
        "reference_answers",
        "reference_entities",
        "reference_parameters",
        "reference_paths",
        "reference_values",
        "relevant_ids",
        "relevant_entities",
        "relevant_parameters",
        "expected_paths",
        "expected_values",
        "gold_paths",
        "gold_answers",
        "ground_truth",
        "judgments",
        "target_answers",
        "answers",
        "labels",
    }
)


def strip_reference_fields(scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Return a shallow-cleaned copy of scenario with reference/ground-truth fields removed (T37)."""
    cleaned: Dict[str, Any] = {}
    for key, val in scenario.items():
        if key in REFERENCE_FIELDS or key.startswith("gold_") or key.startswith("reference_"):
            continue
        if isinstance(val, dict):
            cleaned[key] = strip_reference_fields(val)
        else:
            cleaned[key] = val
    return cleaned


def load_snapshot_from_json(
    path: Optional[Union[str, Path]] = None,
    *,
    fixture: bool = False,
    expected_snapshot_id: Optional[str] = None,
) -> KnowledgeSnapshot:
    """Load an isolated KnowledgeSnapshot from JSON or synthetic fixture without touching DB."""
    if fixture:
        snap = build_synthetic_conduction_snapshot()
        if expected_snapshot_id and snap.snapshot_id != expected_snapshot_id:
            raise ValueError(
                f"Snapshot ID mismatch: fixture={snap.snapshot_id}, expected={expected_snapshot_id}"
            )
        return snap

    if path is None:
        raise ValueError("Snapshot JSON path is required when fixture=False.")

    snap_path = Path(path)
    if not snap_path.exists():
        raise FileNotFoundError(f"Snapshot file not found: {snap_path}")

    data = json.loads(snap_path.read_text(encoding="utf-8"))

    raw_entities = data.get("entities_by_id") or data.get("entities") or {}
    entities_by_id: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw_entities, list):
        for ent in raw_entities:
            eid = ent["id"]
            entities_by_id[eid] = dict(ent)
    elif isinstance(raw_entities, dict):
        for eid, ent in raw_entities.items():
            ent_copy = dict(ent)
            ent_copy.setdefault("id", eid)
            entities_by_id[eid] = ent_copy

    entity_id_by_name: Dict[str, str] = {}
    for eid, ent in entities_by_id.items():
        name = ent.get("name")
        if name:
            entity_id_by_name[name] = eid

    from dataclasses import fields as dc_fields
    valid_edge_fields = {f.name for f in dc_fields(SnapshotEdge)}
    edges: List[SnapshotEdge] = []
    evidence_set = set(data.get("evidence_ids") or [])
    for raw_edge in data.get("edges", []):
        filtered_edge = {k: v for k, v in raw_edge.items() if k in valid_edge_fields}
        edge = SnapshotEdge(**filtered_edge)
        edges.append(edge)
        evidence_set.update(edge.evidence_ids)

    raw_models = data.get("models") or {}
    models: Dict[str, MathematicalModelSpec] = {}
    if isinstance(raw_models, list):
        for m in raw_models:
            spec = MathematicalModelSpec(**m)
            models[spec.model_id] = spec
            evidence_set.update(spec.evidence_ids)
    elif isinstance(raw_models, dict):
        for mid, m in raw_models.items():
            m_copy = dict(m)
            m_copy.setdefault("model_id", mid)
            spec = MathematicalModelSpec(**m_copy)
            models[spec.model_id] = spec
            evidence_set.update(spec.evidence_ids)

    computed_id = compute_snapshot_id(
        list(entities_by_id.keys()),
        [e.id for e in edges],
        list(models.keys()),
        sorted(evidence_set),
    )

    declared_id = data.get("snapshot_id")
    if declared_id and declared_id != computed_id:
        raise ValueError(
            f"Snapshot ID mismatch in {snap_path}: declared={declared_id}, computed={computed_id}"
        )
    if expected_snapshot_id and computed_id != expected_snapshot_id:
        raise ValueError(
            f"Snapshot ID mismatch: loaded={computed_id}, expected={expected_snapshot_id}"
        )

    return KnowledgeSnapshot(
        snapshot_id=computed_id,
        approved_only=bool(data.get("approved_only", True)),
        fixture_only=bool(data.get("fixture_only", False)),
        entities_by_id=entities_by_id,
        entity_id_by_name=entity_id_by_name,
        edges=edges,
        models=models,
        properties_by_entity=dict(data.get("properties_by_entity") or {}),
    )


def _to_quantity_dict(raw: Dict[str, Any]) -> Dict[str, QuantityValue]:
    out: Dict[str, QuantityValue] = {}
    for key, val in (raw or {}).items():
        if isinstance(val, QuantityValue):
            out[key] = val
        elif isinstance(val, dict):
            out[key] = QuantityValue(**val)
        elif isinstance(val, (int, float)):
            out[key] = QuantityValue(value=float(val))
    return out


def _build_forward_request(
    scenario: Dict[str, Any],
    snapshot: KnowledgeSnapshot,
    config: Dict[str, Any],
) -> ReasoningForwardRequest:
    raw_change = scenario.get("change")
    if isinstance(raw_change, dict):
        change = ChangeRequest(**raw_change)
    else:
        change = ChangeRequest(
            kind=scenario.get("change_kind", "delta"),
            value=float(scenario.get("change_value", 1.0)),
            unit=scenario.get("change_unit", "dimensionless"),
        )

    return ReasoningForwardRequest(
        scenario_id=str(scenario.get("scenario_id", "eval-forward")),
        graph_snapshot_id=snapshot.snapshot_id,
        start_entity_id=scenario.get("start_entity_id"),
        start_entity_name=scenario.get("start_entity_name"),
        start_parameter_id=str(scenario.get("start_parameter_id") or "unknown_parameter"),
        change=change,
        baseline=_to_quantity_dict(scenario.get("baseline") or {}),
        context=dict(scenario.get("context") or {}),
        target_scope=scenario.get("target_scope"),
        approved_only=bool(config.get("approved_only", snapshot.approved_only)),
        max_hops=int(config.get("max_hops", scenario.get("max_hops", 6))),
        max_paths=int(config.get("max_paths", scenario.get("max_paths", 10))),
        max_frontier=int(config.get("max_frontier", scenario.get("max_frontier", 200))),
        timeout_seconds=float(config.get("timeout_seconds", scenario.get("timeout_seconds", 5.0))),
    )


def _build_backward_request(
    scenario: Dict[str, Any],
    snapshot: KnowledgeSnapshot,
    config: Dict[str, Any],
) -> ReasoningBackwardRequest:
    raw_target = scenario.get("target")
    if isinstance(raw_target, dict):
        target = BackwardTargetSpec(**raw_target)
    else:
        target = BackwardTargetSpec(
            entity_id=scenario.get("target_entity_id"),
            entity_name=scenario.get("target_entity_name"),
            parameter_id=str(scenario.get("target_parameter_id") or "unknown_parameter"),
            operator=scenario.get("target_operator", ">="),
            value=float(scenario.get("target_value", 0.0)),
            unit=scenario.get("target_unit", "dimensionless"),
        )

    raw_bounds = scenario.get("bounds") or {}
    bounds = {
        k: (v if isinstance(v, ParameterBound) else ParameterBound(**v))
        for k, v in raw_bounds.items()
    }

    return ReasoningBackwardRequest(
        scenario_id=str(scenario.get("scenario_id", "eval-backward")),
        graph_snapshot_id=snapshot.snapshot_id,
        target=target,
        adjustable_parameters=list(scenario.get("adjustable_parameters") or []),
        fixed_values=_to_quantity_dict(scenario.get("fixed_values") or {}),
        bounds=bounds,
        context=dict(scenario.get("context") or {}),
        approved_only=bool(config.get("approved_only", snapshot.approved_only)),
        max_hops=int(config.get("max_hops", scenario.get("max_hops", 6))),
        max_paths=int(config.get("max_paths", scenario.get("max_paths", 10))),
        max_frontier=int(config.get("max_frontier", scenario.get("max_frontier", 200))),
        timeout_seconds=float(config.get("timeout_seconds", scenario.get("timeout_seconds", 5.0))),
    )


class ChainReactionAdapter:
    """Adapter that runs ChainReaction reasoning_service on isolated scenarios."""

    method_id: str = "chainreaction"

    def predict(
        self,
        scenario: Dict[str, Any],
        snapshot: KnowledgeSnapshot,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        cfg = dict(config or {})
        clean_scenario = strip_reference_fields(scenario)
        scenario_id = str(clean_scenario.get("scenario_id", "unknown"))
        direction = str(clean_scenario.get("direction", "forward")).lower()

        scenario_snap_id = clean_scenario.get("graph_snapshot_id") or clean_scenario.get("snapshot_id")
        if scenario_snap_id and scenario_snap_id != snapshot.snapshot_id:
            raise ValueError(
                f"Snapshot ID mismatch for scenario {scenario_id}: "
                f"scenario={scenario_snap_id}, snapshot={snapshot.snapshot_id}"
            )

        timeout_s = float(cfg.get("timeout_seconds", clean_scenario.get("timeout_seconds", 5.0)))
        t0 = time.perf_counter()

        try:
            if direction == "backward":
                req = _build_backward_request(clean_scenario, snapshot, cfg)
                fn = reasoning_service.run_backward
            elif direction == "forward":
                req = _build_forward_request(clean_scenario, snapshot, cfg)
                fn = reasoning_service.run_forward
            else:
                raise ValueError(f"Unsupported reasoning direction: {direction!r}")

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(fn, req, None, snapshot)
                result = future.result(timeout=timeout_s)

            export = reasoning_service.to_evaluation_export(result)
            export["runtime_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return export
        except FuturesTimeoutError:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return {
                "scenario_id": scenario_id,
                "graph_snapshot_id": snapshot.snapshot_id,
                "direction": direction,
                "status": "error",
                "epistemic_status": "unknown",
                "error_detail": f"TimeoutError: execution exceeded {timeout_s}s",
                "paths": [],
                "backward_candidates": [],
                "unresolved": [],
                "search_truncated": True,
                "truncation_reason": "timeout",
                "runtime_ms": elapsed_ms,
            }
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return {
                "scenario_id": scenario_id,
                "graph_snapshot_id": snapshot.snapshot_id,
                "direction": direction,
                "status": "error",
                "epistemic_status": "unknown",
                "error_detail": f"{type(exc).__name__}: {exc}",
                "paths": [],
                "backward_candidates": [],
                "unresolved": [],
                "search_truncated": False,
                "runtime_ms": elapsed_ms,
            }
