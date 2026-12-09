"""Output normalization for ChainReaction and baseline predictions."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

VALID_RANKING_UNITS = frozenset({"entity", "parameter", "path"})


def _extract_raw_candidates(
    raw_output: Dict[str, Any],
    ranking_unit: str,
    scenario: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Extract candidate records from raw_output without inventing missing data."""
    if "ranked_candidates" in raw_output and isinstance(raw_output["ranked_candidates"], list):
        extracted: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_output["ranked_candidates"]):
            if not isinstance(item, dict):
                continue
            cid: Optional[str] = None
            if ranking_unit == "entity":
                cid = item.get("entity_id") or item.get("candidate_id")
            elif ranking_unit == "parameter":
                cid = item.get("parameter_id") or item.get("candidate_id")
            elif ranking_unit == "path":
                cid = item.get("path_id") or item.get("candidate_id")
            if not cid:
                continue
            score = item.get("score")
            if score is None:
                rank_val = item.get("rank") or (idx + 1)
                score = 1.0 / float(rank_val)
            extracted.append(
                {
                    "candidate_id": str(cid),
                    "score": float(score),
                    "entity_id": item.get("entity_id"),
                    "parameter_id": item.get("parameter_id"),
                    "path_id": item.get("path_id"),
                    "metadata": dict(item.get("metadata") or {}),
                }
            )
        return extracted

    candidates: List[Dict[str, Any]] = []
    paths = raw_output.get("paths") or []
    backward_cands = raw_output.get("backward_candidates") or []

    if ranking_unit == "entity":
        start_eid = scenario.get("start_entity_id")
        for p_idx, path in enumerate(paths):
            p_rank = float(path.get("rank") or (p_idx + 1))
            base_score = 1.0 / p_rank
            eids = path.get("entity_ids") or []
            target_eids = [eid for eid in eids[1:] if eid] if len(eids) > 1 else [eid for eid in eids if eid]
            for eid in target_eids:
                if eid == start_eid and len(eids) > 1:
                    continue
                candidates.append(
                    {
                        "candidate_id": str(eid),
                        "score": base_score,
                        "entity_id": str(eid),
                        "parameter_id": None,
                        "path_id": path.get("path_id"),
                        "metadata": {"epistemic_status": path.get("epistemic_status")},
                    }
                )
        for c_idx, cand in enumerate(backward_cands):
            eid = cand.get("entity_id")
            if not eid:
                continue
            c_rank = float(cand.get("rank") or (c_idx + 1))
            candidates.append(
                {
                    "candidate_id": str(eid),
                    "score": 1.0 / c_rank,
                    "entity_id": str(eid),
                    "parameter_id": cand.get("parameter_id"),
                    "path_id": cand.get("path_id"),
                    "metadata": {
                        "status_code": cand.get("status_code"),
                        "epistemic_status": cand.get("epistemic_status"),
                    },
                }
            )

    elif ranking_unit == "parameter":
        for c_idx, cand in enumerate(backward_cands):
            pid = cand.get("parameter_id")
            if not pid:
                continue
            c_rank = float(cand.get("rank") or (c_idx + 1))
            candidates.append(
                {
                    "candidate_id": str(pid),
                    "score": 1.0 / c_rank,
                    "entity_id": cand.get("entity_id"),
                    "parameter_id": str(pid),
                    "path_id": cand.get("path_id"),
                    "metadata": {
                        "status_code": cand.get("status_code"),
                        "epistemic_status": cand.get("epistemic_status"),
                    },
                }
            )
        for p_idx, path in enumerate(paths):
            p_rank = float(path.get("rank") or (p_idx + 1))
            base_score = 1.0 / p_rank
            for step in path.get("steps") or []:
                pid = step.get("parameter_id")
                if pid:
                    candidates.append(
                        {
                            "candidate_id": str(pid),
                            "score": base_score,
                            "entity_id": step.get("to_entity_id"),
                            "parameter_id": str(pid),
                            "path_id": path.get("path_id"),
                            "metadata": {"relationship_id": step.get("relationship_id")},
                        }
                    )
                calc = step.get("calculation") or {}
                sens = calc.get("sensitivity") or {}
                out_pid = sens.get("output_parameter_id")
                if out_pid:
                    candidates.append(
                        {
                            "candidate_id": str(out_pid),
                            "score": base_score,
                            "entity_id": step.get("to_entity_id"),
                            "parameter_id": str(out_pid),
                            "path_id": path.get("path_id"),
                            "metadata": {"model_id": calc.get("model_id")},
                        }
                    )

    elif ranking_unit == "path":
        for p_idx, path in enumerate(paths):
            pid = path.get("path_id")
            if not pid:
                eids = path.get("entity_ids") or []
                if eids:
                    pid = "->".join(str(x) for x in eids)
            if not pid:
                continue
            p_rank = float(path.get("rank") or (p_idx + 1))
            candidates.append(
                {
                    "candidate_id": str(pid),
                    "score": 1.0 / p_rank,
                    "entity_id": (path.get("entity_ids") or [None])[-1],
                    "parameter_id": None,
                    "path_id": str(pid),
                    "metadata": {
                        "entity_ids": path.get("entity_ids") or [],
                        "relationship_ids": path.get("relationship_ids") or [],
                    },
                }
            )

    return candidates


def _extract_numeric_predictions(raw_output: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract numeric predictions from calculation traces or backward candidates."""
    preds: List[Dict[str, Any]] = []

    top_calc = raw_output.get("calculation")
    if isinstance(top_calc, dict):
        changed = top_calc.get("changed_output")
        if isinstance(changed, dict) and changed.get("value") is not None:
            preds.append(
                {
                    "model_id": top_calc.get("model_id"),
                    "parameter_id": (top_calc.get("sensitivity") or {}).get("output_parameter_id"),
                    "value": float(changed["value"]),
                    "unit": changed.get("unit", "dimensionless"),
                }
            )

    for path in raw_output.get("paths") or []:
        for step in path.get("steps") or []:
            calc = step.get("calculation")
            if isinstance(calc, dict):
                changed = calc.get("changed_output")
                if isinstance(changed, dict) and changed.get("value") is not None:
                    preds.append(
                        {
                            "model_id": calc.get("model_id"),
                            "parameter_id": (calc.get("sensitivity") or {}).get("output_parameter_id")
                            or step.get("parameter_id"),
                            "value": float(changed["value"]),
                            "unit": changed.get("unit", "dimensionless"),
                        }
                    )

    for cand in raw_output.get("backward_candidates") or []:
        req_val = cand.get("required_value")
        if isinstance(req_val, dict) and req_val.get("value") is not None:
            preds.append(
                {
                    "model_id": cand.get("model_id"),
                    "parameter_id": cand.get("parameter_id"),
                    "value": float(req_val["value"]),
                    "unit": req_val.get("unit", "dimensionless"),
                }
            )

    return preds


def normalize_output(
    raw_output: Dict[str, Any],
    method_id: str,
    run_id: str,
    scenario: Dict[str, Any],
    ranking_unit: str = "entity",
) -> Dict[str, Any]:
    """Normalize raw method output into deterministic NormalizedResult dict."""
    if ranking_unit not in VALID_RANKING_UNITS:
        raise ValueError(
            f"Unsupported ranking_unit={ranking_unit!r}. Expected one of {sorted(VALID_RANKING_UNITS)}."
        )

    raw_candidates = _extract_raw_candidates(raw_output, ranking_unit, scenario)
    dedup: Dict[str, Dict[str, Any]] = {}
    duplicate_count = 0

    for item in raw_candidates:
        cid = item["candidate_id"]
        if cid in dedup:
            duplicate_count += 1
            if item["score"] > dedup[cid]["score"]:
                dedup[cid] = item
        else:
            dedup[cid] = item

    sorted_items: List[Tuple[str, Dict[str, Any]]] = sorted(
        dedup.items(),
        key=lambda kv: (-kv[1]["score"], kv[0]),
    )

    ranked_candidates: List[Dict[str, Any]] = []
    for idx, (_, item) in enumerate(sorted_items, start=1):
        ranked_candidates.append(
            {
                "rank": idx,
                "candidate_id": item["candidate_id"],
                "score": round(float(item["score"]), 8),
                "entity_id": item.get("entity_id"),
                "parameter_id": item.get("parameter_id"),
                "path_id": item.get("path_id"),
                "metadata": item.get("metadata") or {},
            }
        )

    paths = list(raw_output.get("paths") or [])
    diagnostics: Dict[str, Any] = {}
    for key in ("error_detail", "diagnostic", "coverage", "corpus_version", "scorer", "truncation_reason"):
        if key in raw_output and raw_output[key] is not None:
            diagnostics[key] = raw_output[key]

    return {
        "run_id": run_id,
        "method_id": method_id,
        "scenario_id": str(scenario.get("scenario_id") or raw_output.get("scenario_id") or "unknown"),
        "direction": str(scenario.get("direction") or raw_output.get("direction") or "forward"),
        "split": scenario.get("split", "eval"),
        "ranking_unit": ranking_unit,
        "status": str(raw_output.get("status", "completed")),
        "epistemic_status": str(raw_output.get("epistemic_status", "unknown")),
        "graph_snapshot_id": raw_output.get("graph_snapshot_id"),
        "ranked_candidates": ranked_candidates,
        "raw_duplicate_count": duplicate_count,
        "paths": paths,
        "path_metrics_applicable": bool(raw_output.get("path_metrics_applicable", True)),
        "numeric_predictions": _extract_numeric_predictions(raw_output),
        "unresolved": list(raw_output.get("unresolved") or []),
        "search_truncated": bool(raw_output.get("search_truncated", False)),
        "runtime_ms": float(raw_output.get("runtime_ms", 0.0)),
        "diagnostics": diagnostics,
    }
