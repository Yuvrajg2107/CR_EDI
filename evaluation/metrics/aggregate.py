"""Aggregation utilities for macro/micro metrics and stratified reporting."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional, Sequence


_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "method": ("method", "method_id"),
    "method_id": ("method_id", "method"),
    "case": ("case", "scenario_id", "case_id"),
    "scenario_id": ("scenario_id", "case", "case_id"),
    "direction": ("direction",),
    "domain": ("domain",),
}

_FLAT_NUMERIC_METRICS: tuple[str, ...] = (
    "judgment_coverage",
    "path_accuracy",
    "path_availability",
    "strict_valid_path",
    "absolute_error",
    "relative_error",
    "within_tolerance_rate",
    "calculation_coverage",
    "runtime_ms",
)


def _get_group_value(record: dict[str, Any], key: str) -> str:
    aliases = _KEY_ALIASES.get(key, (key,))
    for alias in aliases:
        val = record.get(alias)
        if val is not None:
            return str(val)
    return "unknown"


def _extract_numeric_metrics(record: dict[str, Any]) -> dict[str, float]:
    """Extract scalar numeric metrics from a query evaluation record."""
    metrics: dict[str, float] = {}

    for name in _FLAT_NUMERIC_METRICS:
        val = record.get(name)
        if isinstance(val, bool):
            metrics[name] = 1.0 if val else 0.0
        elif isinstance(val, (int, float)):
            metrics[name] = float(val)

    # Nested retrieval P@K / R@K
    p_at_k = record.get("precision_at_k") or {}
    if isinstance(p_at_k, dict):
        for k, entry in p_at_k.items():
            val = entry.get("precision") if isinstance(entry, dict) else entry
            if isinstance(val, (int, float)):
                metrics[f"P@{k}"] = float(val)

    r_at_k = record.get("recall_at_k") or {}
    if isinstance(r_at_k, dict):
        for k, entry in r_at_k.items():
            val = entry.get("recall") if isinstance(entry, dict) else entry
            if isinstance(val, (int, float)):
                metrics[f"R@{k}"] = float(val)

    # Nested path / quantitative sub-dicts if caller stored them under "paths" / "quantitative"
    paths_sub = record.get("path_metrics") or record.get("paths_eval")
    if isinstance(paths_sub, dict):
        for k in ("path_accuracy", "path_availability", "strict_valid_path", "judgment_coverage"):
            val = paths_sub.get(k)
            if isinstance(val, (int, float)) and k not in metrics:
                metrics[k] = float(val)

    quant_sub = record.get("quantitative_metrics") or record.get("numeric_eval")
    if isinstance(quant_sub, dict):
        for k in ("absolute_error", "relative_error", "within_tolerance_rate", "calculation_coverage"):
            val = quant_sub.get(k)
            if isinstance(val, (int, float)) and k not in metrics:
                metrics[k] = float(val)

    return metrics


def _summarize_group(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Compute macro means, eligible counts, micro step accuracy, and status rates."""
    total = len(records)
    if total == 0:
        return {
            "total_queries": 0,
            "metrics": {},
            "micro_step_accuracy": None,
            "total_steps": 0,
            "correct_steps": 0,
            "completion_rate": 0.0,
            "abstention_rate": 0.0,
            "error_rate": 0.0,
            "truncation_rate": 0.0,
        }

    metric_values: dict[str, list[float]] = defaultdict(list)
    total_steps = 0
    correct_steps = 0
    completed = 0
    abstained = 0
    errored = 0
    truncated = 0

    for rec in records:
        for m_name, m_val in _extract_numeric_metrics(rec).items():
            metric_values[m_name].append(m_val)

        # Micro step counts (support flat or nested path_metrics)
        step_src = rec.get("path_metrics") if isinstance(rec.get("path_metrics"), dict) else rec
        t_steps = step_src.get("total_steps")
        c_steps = step_src.get("correct_steps")
        if isinstance(t_steps, int) and isinstance(c_steps, int) and t_steps > 0:
            total_steps += t_steps
            correct_steps += c_steps

        status = str(rec.get("status", "")).strip().lower()
        if status == "completed":
            completed += 1
        elif status == "abstained":
            abstained += 1
        elif status == "error":
            errored += 1

        if bool(rec.get("search_truncated", False)) or status == "truncated":
            truncated += 1

    metrics_summary: dict[str, dict[str, Any]] = {}
    for m_name, vals in sorted(metric_values.items()):
        metrics_summary[m_name] = {
            "macro_mean": sum(vals) / len(vals),
            "eligible_count": len(vals),
        }

    micro_step_accuracy: Optional[float] = (
        correct_steps / total_steps if total_steps > 0 else None
    )

    return {
        "total_queries": total,
        "metrics": metrics_summary,
        "micro_step_accuracy": micro_step_accuracy,
        "total_steps": total_steps,
        "correct_steps": correct_steps,
        "completion_rate": completed / total,
        "abstention_rate": abstained / total,
        "error_rate": errored / total,
        "truncation_rate": truncated / total,
    }


def aggregate_results(
    query_results: Sequence[dict[str, Any]],
    group_keys: Sequence[str] = ("method", "direction", "domain", "case"),
) -> dict[str, Any]:
    """Aggregate per-query evaluation results overall and stratified by `group_keys`.

    Computes macro means with eligible counts (excluding None), micro step accuracy,
    and completion/abstention/error/truncation rates.
    """
    overall = _summarize_group(query_results)

    # Joint stratification by all group_keys together
    joint_buckets: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    # Single-dimension stratifications for each requested key
    by_dimension: dict[str, dict[str, list[dict[str, Any]]]] = {
        key: defaultdict(list) for key in group_keys
    }

    for rec in query_results:
        joint_key = tuple(_get_group_value(rec, k) for k in group_keys)
        joint_buckets[joint_key].append(rec)
        for k in group_keys:
            by_dimension[k][_get_group_value(rec, k)].append(rec)

    stratified: dict[str, dict[str, Any]] = {}
    for key_tuple, bucket in sorted(joint_buckets.items()):
        label = " | ".join(f"{k}={v}" for k, v in zip(group_keys, key_tuple))
        stratified[label] = {
            "group": dict(zip(group_keys, key_tuple)),
            **_summarize_group(bucket),
        }

    by_key: dict[str, dict[str, Any]] = {}
    for k, buckets in by_dimension.items():
        by_key[k] = {
            val: _summarize_group(recs)
            for val, recs in sorted(buckets.items())
        }

    return {
        "overall": overall,
        "group_keys": list(group_keys),
        "stratified": stratified,
        "by_key": by_key,
    }
