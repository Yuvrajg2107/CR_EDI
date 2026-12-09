"""Scoring engine for retrieval, path, quantitative, and aggregate evaluation metrics."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union


def _load_jsonl_or_json(path: Union[str, Path]) -> List[Dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    if p.suffix.lower() == ".jsonl":
        rows: List[Dict[str, Any]] = []
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows
    data = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("judgments"), list):
        return data["judgments"]
    raise ValueError(f"Unsupported judgments format in {p}")


def _extract_relevance(judgment: Dict[str, Any]) -> Tuple[Set[str], Dict[str, float]]:
    grades_raw = judgment.get("relevance_grades") or {}
    grades: Dict[str, float] = {str(k): float(v) for k, v in grades_raw.items() if float(v) > 0.0}

    rel_ids: Set[str] = set(grades.keys())
    for key in (
        "relevant_ids",
        "relevant_entities",
        "relevant_parameters",
        "reference_answers",
        "reference_entities",
        "reference_parameters",
        "gold_answers",
    ):
        vals = judgment.get(key)
        if isinstance(vals, list):
            for v in vals:
                s = str(v)
                rel_ids.add(s)
                grades.setdefault(s, 1.0)
    if not rel_ids and isinstance(judgment.get("expected_causal_chain"), list):
        chain = judgment["expected_causal_chain"]
        for v in (chain[1:] if len(chain) > 1 else chain):
            s = str(v)
            rel_ids.add(s)
            grades.setdefault(s, 1.0)
    return rel_ids, grades


def _compute_retrieval_metrics(
    ranked_ids: Sequence[str],
    rel_ids: Set[str],
    grades: Dict[str, float],
    k: int,
) -> Dict[str, float]:
    top_k = list(ranked_ids[:k])
    if not rel_ids:
        return {
            "precision_at_k": 0.0,
            "recall_at_k": 0.0,
            "f1_at_k": 0.0,
            "hit_at_k": 0.0,
            "mrr": 0.0,
            "ndcg_at_k": 0.0,
            "map_at_k": 0.0,
        }

    hits = [1 if cid in rel_ids else 0 for cid in top_k]
    n_hits = sum(hits)
    precision = n_hits / float(k) if k > 0 else 0.0
    recall = n_hits / float(len(rel_ids))
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0.0 else 0.0
    hit_at_k = 1.0 if n_hits > 0 else 0.0

    mrr = 0.0
    for idx, cid in enumerate(ranked_ids, start=1):
        if cid in rel_ids:
            mrr = 1.0 / float(idx)
            break

    # AP@K
    ap_sum = 0.0
    running_hits = 0
    for idx, cid in enumerate(top_k, start=1):
        if cid in rel_ids:
            running_hits += 1
            ap_sum += running_hits / float(idx)
    map_at_k = ap_sum / float(min(len(rel_ids), k))

    # nDCG@K
    dcg = 0.0
    for idx, cid in enumerate(top_k, start=1):
        g = grades.get(cid, 0.0)
        if g > 0.0:
            dcg += (2.0 ** g - 1.0) / math.log2(idx + 1.0)

    ideal_grades = sorted(grades.values(), reverse=True)[:k]
    idcg = 0.0
    for idx, g in enumerate(ideal_grades, start=1):
        if g > 0.0:
            idcg += (2.0 ** g - 1.0) / math.log2(idx + 1.0)
    ndcg = (dcg / idcg) if idcg > 0.0 else 0.0

    return {
        "precision_at_k": round(precision, 6),
        "recall_at_k": round(recall, 6),
        "f1_at_k": round(f1, 6),
        "hit_at_k": hit_at_k,
        "mrr": round(mrr, 6),
        "ndcg_at_k": round(ndcg, 6),
        "map_at_k": round(map_at_k, 6),
    }


def _set_f1(pred_set: Set[str], ref_set: Set[str]) -> float:
    if not pred_set or not ref_set:
        return 0.0
    inter = len(pred_set & ref_set)
    if inter == 0:
        return 0.0
    p = inter / float(len(pred_set))
    r = inter / float(len(ref_set))
    return 2.0 * p * r / (p + r)


def _assess_paths(pred: Dict[str, Any], judgment: Dict[str, Any]) -> Dict[str, Any]:
    base = {
        "run_id": pred.get("run_id"),
        "method_id": pred.get("method_id"),
        "scenario_id": pred.get("scenario_id"),
        "direction": pred.get("direction"),
    }
    if not pred.get("path_metrics_applicable", True):
        return {**base, "status": "not_applicable", "reason": "method_does_not_produce_paths"}

    ref_paths = (
        judgment.get("reference_paths")
        or judgment.get("expected_paths")
        or judgment.get("gold_paths")
        or []
    )
    if not ref_paths and isinstance(judgment.get("expected_causal_chain"), list) and judgment["expected_causal_chain"]:
        ref_paths = [judgment["expected_causal_chain"]]
    pred_paths = pred.get("paths") or []
    if not ref_paths:
        return {**base, "status": "not_applicable", "reason": "no_reference_paths"}

    valid_count = sum(
        1 for p in pred_paths if p.get("entity_ids") and int(p.get("unresolved_step_count", 0)) == 0
    )
    valid_path_rate = valid_count / float(len(pred_paths)) if pred_paths else 0.0

    exact_match = 0.0
    best_edge_f1 = 0.0
    best_node_f1 = 0.0

    for pp in pred_paths:
        p_nodes = [str(x) for x in (pp.get("entity_ids") or pp.get("node_ids") or [])]
        p_edges = [str(x) for x in (pp.get("relationship_ids") or pp.get("edge_ids") or [])]
        for rp in ref_paths:
            if isinstance(rp, dict):
                r_nodes = [str(x) for x in (rp.get("entity_ids") or rp.get("node_ids") or [])]
                r_edges = [str(x) for x in (rp.get("relationship_ids") or rp.get("edge_ids") or [])]
            elif isinstance(rp, list):
                r_nodes = [str(x) for x in rp]
                r_edges = []
            else:
                continue

            if (r_edges and p_edges == r_edges) or (r_nodes and p_nodes == r_nodes):
                exact_match = 1.0
            if r_edges:
                best_edge_f1 = max(best_edge_f1, _set_f1(set(p_edges), set(r_edges)))
            if r_nodes:
                best_node_f1 = max(best_node_f1, _set_f1(set(p_nodes), set(r_nodes)))

    return {
        **base,
        "status": "assessed",
        "predicted_path_count": len(pred_paths),
        "reference_path_count": len(ref_paths),
        "path_exact_match": exact_match,
        "best_edge_f1": round(best_edge_f1, 6),
        "best_node_f1": round(best_node_f1, 6),
        "valid_path_rate": round(valid_path_rate, 6),
    }


def _assess_numeric(pred: Dict[str, Any], judgment: Dict[str, Any]) -> Dict[str, Any]:
    base = {
        "run_id": pred.get("run_id"),
        "method_id": pred.get("method_id"),
        "scenario_id": pred.get("scenario_id"),
        "direction": pred.get("direction"),
    }
    ref_vals = judgment.get("reference_values") or judgment.get("expected_values") or {}
    if not ref_vals:
        if isinstance(judgment.get("expected_changed_output"), dict):
            ref_vals = {"changed_output": judgment["expected_changed_output"]}
        elif isinstance(judgment.get("expected_threshold_value"), dict):
            ref_vals = {"threshold_value": judgment["expected_threshold_value"]}
    if not ref_vals:
        return {**base, "status": "not_applicable", "reason": "no_reference_values"}

    pred_list = pred.get("numeric_predictions") or []
    if not pred_list:
        return {
            **base,
            "status": "missing_prediction",
            "abs_error": None,
            "rel_error": None,
            "within_tolerance": False,
        }

    tol = float(judgment.get("tolerance", 0.05))
    pred_by_param = {
        str(p.get("parameter_id")): float(p["value"])
        for p in pred_list
        if p.get("parameter_id") is not None and p.get("value") is not None
    }

    abs_errors: List[float] = []
    rel_errors: List[float] = []
    matched = 0
    for pid, ref_entry in ref_vals.items():
        ref_val = float(ref_entry["value"]) if isinstance(ref_entry, dict) else float(ref_entry)
        if pid in pred_by_param:
            pval = pred_by_param[pid]
        elif len(pred_list) == 1 and pred_list[0].get("value") is not None:
            pval = float(pred_list[0]["value"])
        else:
            continue
        matched += 1
        ae = abs(pval - ref_val)
        re = ae / abs(ref_val) if abs(ref_val) > 1e-12 else (0.0 if ae <= 1e-12 else 1.0)
        abs_errors.append(ae)
        rel_errors.append(re)

    if matched == 0:
        return {
            **base,
            "status": "missing_prediction",
            "abs_error": None,
            "rel_error": None,
            "within_tolerance": False,
        }

    mean_ae = sum(abs_errors) / float(len(abs_errors))
    mean_re = sum(rel_errors) / float(len(rel_errors))
    return {
        **base,
        "status": "assessed",
        "matched_parameters": matched,
        "abs_error": round(mean_ae, 6),
        "rel_error": round(mean_re, 6),
        "within_tolerance": mean_re <= tol,
    }


def score_run(
    run_dir: Union[str, Path],
    judgments_path: Union[str, Path, Sequence[Union[str, Path]]],
    k_values: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Score normalized predictions against locked judgments and write CSV/JSONL artifacts."""
    r_dir = Path(run_dir)
    norm_file = r_dir / "predictions_normalized.jsonl"
    manifest_file = r_dir / "run_manifest.json"
    if not norm_file.exists():
        raise FileNotFoundError(f"predictions_normalized.jsonl not found in {r_dir}")

    run_manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    ks = sorted(set(int(k) for k in (k_values or run_manifest.get("k_values") or [1, 3, 5])))

    predictions = _load_jsonl_or_json(norm_file)
    if isinstance(judgments_path, (list, tuple)):
        judgments_list: List[Dict[str, Any]] = []
        for jp in judgments_path:
            judgments_list.extend(_load_jsonl_or_json(jp))
    else:
        judgments_list = _load_jsonl_or_json(judgments_path)
    judgments_by_id: Dict[str, Dict[str, Any]] = {
        str(j["scenario_id"]): j for j in judgments_list if "scenario_id" in j
    }

    query_rows: List[Dict[str, Any]] = []
    path_rows: List[Dict[str, Any]] = []
    numeric_rows: List[Dict[str, Any]] = []
    failure_rows: List[Dict[str, Any]] = []

    for pred in predictions:
        sid = str(pred["scenario_id"])
        judgment = judgments_by_id.get(sid)
        if judgment is None:
            continue

        rel_ids, grades = _extract_relevance(judgment)
        ranked_ids = [str(c["candidate_id"]) for c in (pred.get("ranked_candidates") or [])]

        max_k_hit = 0.0
        for k in ks:
            m = _compute_retrieval_metrics(ranked_ids, rel_ids, grades, k)
            if k == max(ks):
                max_k_hit = m["hit_at_k"]
            query_rows.append(
                {
                    "run_id": pred.get("run_id"),
                    "method_id": pred.get("method_id"),
                    "scenario_id": sid,
                    "direction": pred.get("direction"),
                    "split": pred.get("split"),
                    "status": pred.get("status"),
                    "search_truncated": pred.get("search_truncated", False),
                    "runtime_ms": pred.get("runtime_ms", 0.0),
                    "k": k,
                    **m,
                }
            )

        path_rows.append(_assess_paths(pred, judgment))
        numeric_rows.append(_assess_numeric(pred, judgment))

        # Failure taxonomy
        diag = (pred.get("diagnostics") or {}).get("diagnostic")
        failure_reasons: List[str] = []
        if pred.get("status") == "error":
            failure_reasons.append("execution_error")
        elif pred.get("status") == "unresolved":
            failure_reasons.append("unresolved")
        if pred.get("search_truncated"):
            failure_reasons.append("truncated")
        if diag == "no_neighborhood":
            failure_reasons.append("no_neighborhood")
        if rel_ids and max_k_hit == 0.0:
            failure_reasons.append("no_retrieval_hit")

        if failure_reasons:
            failure_rows.append(
                {
                    "run_id": pred.get("run_id"),
                    "method_id": pred.get("method_id"),
                    "scenario_id": sid,
                    "direction": pred.get("direction"),
                    "status": pred.get("status"),
                    "failure_categories": failure_reasons,
                    "error_detail": (pred.get("diagnostics") or {}).get("error_detail"),
                }
            )

    # Aggregate stratified by (method_id, direction, k)
    groups: Dict[Tuple[str, str, int], List[Dict[str, Any]]] = {}
    for row in query_rows:
        key = (str(row["method_id"]), str(row["direction"]), int(row["k"]))
        groups.setdefault(key, []).append(row)

    agg_rows: List[Dict[str, Any]] = []
    for (method_id, direction, k), rows in sorted(groups.items()):
        n = float(len(rows))
        agg_rows.append(
            {
                "method_id": method_id,
                "direction": direction,
                "k": k,
                "scenario_count": len(rows),
                "mean_precision_at_k": round(sum(r["precision_at_k"] for r in rows) / n, 6),
                "mean_recall_at_k": round(sum(r["recall_at_k"] for r in rows) / n, 6),
                "mean_f1_at_k": round(sum(r["f1_at_k"] for r in rows) / n, 6),
                "mean_hit_at_k": round(sum(r["hit_at_k"] for r in rows) / n, 6),
                "mean_mrr": round(sum(r["mrr"] for r in rows) / n, 6),
                "mean_ndcg_at_k": round(sum(r["ndcg_at_k"] for r in rows) / n, 6),
                "mean_map_at_k": round(sum(r["map_at_k"] for r in rows) / n, 6),
                "error_rate": round(sum(1 for r in rows if r["status"] == "error") / n, 6),
                "truncated_rate": round(sum(1 for r in rows if r["search_truncated"]) / n, 6),
                "mean_runtime_ms": round(sum(float(r["runtime_ms"]) for r in rows) / n, 3),
            }
        )

    # Write output files
    query_csv = r_dir / "query_metrics.csv"
    query_fields = [
        "run_id", "method_id", "scenario_id", "direction", "split", "status",
        "search_truncated", "runtime_ms", "k",
        "precision_at_k", "recall_at_k", "f1_at_k", "hit_at_k", "mrr", "ndcg_at_k", "map_at_k",
    ]
    with query_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=query_fields)
        writer.writeheader()
        writer.writerows(query_rows)

    agg_csv = r_dir / "aggregate_metrics.csv"
    agg_fields = [
        "method_id", "direction", "k", "scenario_count",
        "mean_precision_at_k", "mean_recall_at_k", "mean_f1_at_k", "mean_hit_at_k",
        "mean_mrr", "mean_ndcg_at_k", "mean_map_at_k",
        "error_rate", "truncated_rate", "mean_runtime_ms",
    ]
    with agg_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=agg_fields)
        writer.writeheader()
        writer.writerows(agg_rows)

    with (r_dir / "path_assessments.jsonl").open("w", encoding="utf-8") as f:
        for row in path_rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")

    with (r_dir / "numeric_assessments.jsonl").open("w", encoding="utf-8") as f:
        for row in numeric_rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")

    with (r_dir / "failure_cases.jsonl").open("w", encoding="utf-8") as f:
        for row in failure_rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")

    return {
        "run_dir": str(r_dir),
        "query_metrics_count": len(query_rows),
        "aggregate_rows_count": len(agg_rows),
        "path_assessments_count": len(path_rows),
        "numeric_assessments_count": len(numeric_rows),
        "failure_cases_count": len(failure_rows),
    }
