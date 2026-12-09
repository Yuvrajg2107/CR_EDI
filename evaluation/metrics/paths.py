"""Path-level reasoning evaluation metrics (T20-T25)."""

from __future__ import annotations

from typing import Any, Optional, Sequence

from evaluation.schemas import NormalizedPath

_CORRECT_LABELS = frozenset({"correct", "valid", "supported", "true", "pass"})
_INCORRECT_LABELS = frozenset({"incorrect", "invalid", "contradicted", "false", "fail"})


def _normalize_step_verdict(entry: Any) -> tuple[str, Optional[bool], Optional[bool]]:
    """Normalize a step judgment entry to (status, context_compatible, coherent)."""
    if entry is None:
        return "unjudged", None, None

    if isinstance(entry, bool):
        return ("correct" if entry else "incorrect"), None, None

    if isinstance(entry, str):
        val = entry.strip().lower()
        if val in _CORRECT_LABELS:
            return "correct", None, None
        if val in _INCORRECT_LABELS:
            return "incorrect", None, None
        return "unjudged", None, None

    if isinstance(entry, dict):
        ctx = entry.get("context_compatible")
        coh = entry.get("coherent")
        if "correct" in entry and isinstance(entry["correct"], bool):
            return ("correct" if entry["correct"] else "incorrect"), ctx, coh
        raw = entry.get("verdict") or entry.get("label") or entry.get("status") or entry.get("judgment")
        if raw is not None:
            status, _, _ = _normalize_step_verdict(raw)
            return status, ctx, coh
        return "unjudged", ctx, coh

    return "unjudged", None, None


def _build_judgment_index(
    step_judgments: dict[str, Any] | Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Build a lookup dictionary for step judgments."""
    if isinstance(step_judgments, dict):
        return {str(k): v for k, v in step_judgments.items()}

    index: dict[str, Any] = {}
    for item in step_judgments:
        if not isinstance(item, dict):
            continue
        for key_field in ("step_id", "edge_id", "id"):
            if item.get(key_field):
                index[str(item[key_field])] = item
        src = item.get("source_id") or item.get("from_id") or item.get("source")
        tgt = item.get("target_id") or item.get("to_id") or item.get("target")
        rel = item.get("relation") or item.get("edge_type") or ""
        if src is not None and tgt is not None:
            if rel:
                index[f"{src}|{rel}|{tgt}"] = item
            index[f"{src}->{tgt}"] = item
    return index


def _extract_steps(path: NormalizedPath | dict[str, Any]) -> list[dict[str, Any]]:
    """Extract normalized step dicts from a NormalizedPath or raw dict."""
    if isinstance(path, NormalizedPath):
        steps = list(path.steps)
        edge_ids = list(path.edge_ids)
        node_ids = list(path.node_ids)
    else:
        steps = list(path.get("steps") or [])
        edge_ids = list(path.get("edge_ids") or [])
        node_ids = list(path.get("node_ids") or [])

    if steps:
        return [s if isinstance(s, dict) else {"step_id": str(s)} for s in steps]
    if edge_ids:
        return [{"edge_id": str(eid)} for eid in edge_ids]
    if len(node_ids) >= 2:
        return [
            {"source_id": str(node_ids[i]), "target_id": str(node_ids[i + 1])}
            for i in range(len(node_ids) - 1)
        ]
    return []


def _lookup_step_judgment(step: dict[str, Any], index: dict[str, Any]) -> Any:
    for key_field in ("step_id", "edge_id", "id"):
        val = step.get(key_field)
        if val is not None and str(val) in index:
            return index[str(val)]

    src = step.get("source_id") or step.get("from_id") or step.get("source")
    tgt = step.get("target_id") or step.get("to_id") or step.get("target")
    rel = step.get("relation") or step.get("edge_type") or ""
    if src is not None and tgt is not None:
        triple_key = f"{src}|{rel}|{tgt}"
        if rel and triple_key in index:
            return index[triple_key]
        pair_key = f"{src}->{tgt}"
        if pair_key in index:
            return index[pair_key]
    return None


def evaluate_paths(
    paths: Sequence[NormalizedPath | dict[str, Any]],
    step_judgments: dict[str, Any] | Sequence[dict[str, Any]],
    protocol: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Evaluate reasoning paths against step-level ground-truth judgments (T20-T25).

    Returns:
    - status: "not_applicable" when method lacks path capability (T25), else "evaluated"
    - path_availability: 1 if at least one non-empty path exists, else 0
    - path_accuracy: correct_steps / total_steps (None if total_steps == 0)
    - judgment_coverage: judged_steps / total_steps (None if total_steps == 0)
    - strict_valid_path: 1 iff at least one non-empty path has all steps correct AND
      context_compatible AND coherent, else 0
    """
    proto = protocol or {}
    if (
        proto.get("supports_paths") is False
        or proto.get("has_path_capability") is False
        or proto.get("status") == "not_applicable"
    ):
        return {
            "status": "not_applicable",
            "reason": "method_lacks_path_capability",
            "path_availability": None,
            "path_accuracy": None,
            "judgment_coverage": None,
            "strict_valid_path": None,
            "total_paths": 0,
            "nonempty_paths": 0,
            "total_steps": 0,
            "correct_steps": 0,
            "incorrect_steps": 0,
            "unjudged_steps": 0,
            "judged_steps": 0,
            "path_evaluations": [],
        }

    index = _build_judgment_index(step_judgments)
    total_steps = 0
    correct_steps = 0
    incorrect_steps = 0
    unjudged_steps = 0
    nonempty_paths = 0
    any_strict_valid = False
    path_evaluations: list[dict[str, Any]] = []

    for idx, path in enumerate(paths):
        steps = _extract_steps(path)
        if not steps:
            path_evaluations.append(
                {
                    "path_index": idx,
                    "path_id": path.path_id if isinstance(path, NormalizedPath) else path.get("path_id"),
                    "step_count": 0,
                    "correct_steps": 0,
                    "incorrect_steps": 0,
                    "unjudged_steps": 0,
                    "path_accuracy": None,
                    "judgment_coverage": None,
                    "context_compatible": False,
                    "coherent": False,
                    "strict_valid": False,
                }
            )
            continue

        nonempty_paths += 1
        p_correct = 0
        p_incorrect = 0
        p_unjudged = 0

        path_ctx = (
            path.context_compatible
            if isinstance(path, NormalizedPath)
            else path.get("context_compatible")
        )
        path_coh = (
            path.coherent if isinstance(path, NormalizedPath) else path.get("coherent")
        )
        ctx_ok = True if path_ctx is None else bool(path_ctx)
        coh_ok = True if path_coh is None else bool(path_coh)

        for step in steps:
            entry = _lookup_step_judgment(step, index)
            verdict, step_ctx, step_coh = _normalize_step_verdict(entry)

            if step.get("context_compatible") is False or step_ctx is False:
                ctx_ok = False
            if step.get("coherent") is False or step_coh is False:
                coh_ok = False

            if verdict == "correct":
                p_correct += 1
            elif verdict == "incorrect":
                p_incorrect += 1
            else:
                p_unjudged += 1

        p_total = len(steps)
        p_judged = p_correct + p_incorrect
        total_steps += p_total
        correct_steps += p_correct
        incorrect_steps += p_incorrect
        unjudged_steps += p_unjudged

        strict_valid = (
            p_total > 0
            and p_correct == p_total
            and ctx_ok
            and coh_ok
        )
        if strict_valid:
            any_strict_valid = True

        path_evaluations.append(
            {
                "path_index": idx,
                "path_id": path.path_id if isinstance(path, NormalizedPath) else path.get("path_id"),
                "step_count": p_total,
                "correct_steps": p_correct,
                "incorrect_steps": p_incorrect,
                "unjudged_steps": p_unjudged,
                "path_accuracy": p_correct / p_total,
                "judgment_coverage": p_judged / p_total,
                "context_compatible": ctx_ok,
                "coherent": coh_ok,
                "strict_valid": strict_valid,
            }
        )

    judged_steps = correct_steps + incorrect_steps
    path_availability = 1 if nonempty_paths > 0 else 0
    path_accuracy = (correct_steps / total_steps) if total_steps > 0 else None
    judgment_coverage = (judged_steps / total_steps) if total_steps > 0 else None
    strict_valid_path = 1 if any_strict_valid else 0

    return {
        "status": "evaluated",
        "reason": None,
        "path_availability": path_availability,
        "path_accuracy": path_accuracy,
        "judgment_coverage": judgment_coverage,
        "strict_valid_path": strict_valid_path,
        "total_paths": len(paths),
        "nonempty_paths": nonempty_paths,
        "total_steps": total_steps,
        "correct_steps": correct_steps,
        "incorrect_steps": incorrect_steps,
        "unjudged_steps": unjudged_steps,
        "judged_steps": judged_steps,
        "path_evaluations": path_evaluations,
    }
