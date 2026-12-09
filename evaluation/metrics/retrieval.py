"""Retrieval metrics: Precision@K, Recall@K, judgment coverage, and negative-case handling."""

from __future__ import annotations

from typing import AbstractSet, Any, Optional, Sequence

from evaluation.schemas import ReferenceJudgment


def _deduplicate_preserving_order(ranked_ids: Sequence[str]) -> tuple[list[str], int]:
    """Return (deduplicated_ids, raw_duplicate_count) preserving first occurrence."""
    seen: set[str] = set()
    deduped: list[str] = []
    for item_id in ranked_ids:
        key = str(item_id)
        if key not in seen:
            seen.add(key)
            deduped.append(key)
    raw_duplicate_count = len(ranked_ids) - len(deduped)
    return deduped, raw_duplicate_count


def _to_str_set(ids: Optional[AbstractSet[str] | Sequence[str]]) -> set[str]:
    if not ids:
        return set()
    return {str(x) for x in ids}


def precision_at_k(
    ranked_ids: Sequence[str],
    relevant_ids: AbstractSet[str] | Sequence[str],
    k: int,
) -> dict[str, Any]:
    """Compute Precision@K using fixed denominator `k` (T17).

    Deduplicates `ranked_ids` preserving first occurrence before truncating to top-k.
    Raises ValueError if k <= 0.
    """
    if k <= 0:
        raise ValueError(f"k must be a positive integer, got {k}.")

    deduped, raw_duplicate_count = _deduplicate_preserving_order(ranked_ids)
    relevant_set = _to_str_set(relevant_ids)
    top_k = deduped[:k]
    returned_count = len(top_k)
    hits = sum(1 for cid in top_k if cid in relevant_set)

    precision = hits / k
    precision_among_returned = (hits / returned_count) if returned_count > 0 else 0.0

    return {
        "precision": precision,
        "hits": hits,
        "k": k,
        "returned_count": returned_count,
        "raw_duplicate_count": raw_duplicate_count,
        "precision_among_returned": precision_among_returned,
    }


def recall_at_k(
    ranked_ids: Sequence[str],
    relevant_ids: AbstractSet[str] | Sequence[str],
    k: int,
    exhaustive_negative: bool = False,
) -> dict[str, Any]:
    """Compute Recall@K, returning None with reason when relevant_ids is empty (T16)."""
    if k <= 0:
        raise ValueError(f"k must be a positive integer, got {k}.")

    deduped, raw_duplicate_count = _deduplicate_preserving_order(ranked_ids)
    relevant_set = _to_str_set(relevant_ids)

    if not relevant_set:
        return {
            "recall": None,
            "hits": 0,
            "total_relevant": 0,
            "k": k,
            "raw_duplicate_count": raw_duplicate_count,
            "reason": "no_known_relevant_items",
            "exhaustive_negative": exhaustive_negative,
        }

    top_k = deduped[:k]
    hits = sum(1 for cid in top_k if cid in relevant_set)
    recall = hits / len(relevant_set)

    return {
        "recall": recall,
        "hits": hits,
        "total_relevant": len(relevant_set),
        "k": k,
        "raw_duplicate_count": raw_duplicate_count,
        "reason": None,
        "exhaustive_negative": exhaustive_negative,
    }


def evaluate_retrieval_query(
    ranked_ids: Sequence[str],
    reference: ReferenceJudgment | dict[str, Any],
    k_values: Sequence[int] = (1, 3, 5, 10),
    nonrelevant_ids: Optional[AbstractSet[str] | Sequence[str]] = None,
    unjudged_ids: Optional[AbstractSet[str] | Sequence[str]] = None,
) -> dict[str, Any]:
    """Evaluate a single retrieval query against reference judgments.

    Deduplicates `ranked_ids` preserving first occurrence, computes P@K and R@K
    for each k in `k_values`, computes judgment coverage, records known-relevance
    policy, and evaluates abstention / false-positive behavior for exhaustive negatives.
    """
    if isinstance(reference, dict):
        ref_rel = _to_str_set(reference.get("relevant_ids"))
        ref_nonrel = _to_str_set(reference.get("nonrelevant_ids"))
        ref_unjudged = _to_str_set(reference.get("unjudged_ids"))
        exhaustive_negative = bool(reference.get("exhaustive_negative", False))
    else:
        ref_rel = _to_str_set(reference.relevant_ids)
        ref_nonrel = _to_str_set(reference.nonrelevant_ids)
        ref_unjudged = _to_str_set(reference.unjudged_ids)
        exhaustive_negative = bool(reference.exhaustive_negative)

    if nonrelevant_ids is not None:
        ref_nonrel = ref_nonrel | _to_str_set(nonrelevant_ids)
    if unjudged_ids is not None:
        ref_unjudged = ref_unjudged | _to_str_set(unjudged_ids)

    deduped, raw_duplicate_count = _deduplicate_preserving_order(ranked_ids)
    judged_set = ref_rel | ref_nonrel

    p_at_k: dict[int, dict[str, Any]] = {}
    r_at_k: dict[int, dict[str, Any]] = {}
    for k in k_values:
        p_at_k[int(k)] = precision_at_k(deduped, ref_rel, int(k))
        r_at_k[int(k)] = recall_at_k(
            deduped,
            ref_rel,
            int(k),
            exhaustive_negative=exhaustive_negative,
        )

    judged_returned = [cid for cid in deduped if cid in judged_set]
    explicit_unjudged = [
        cid for cid in deduped if cid in ref_unjudged or cid not in judged_set
    ]
    returned_total = len(deduped)
    judgment_coverage: Optional[float] = (
        len(judged_returned) / returned_total if returned_total > 0 else None
    )

    is_negative_case = exhaustive_negative and len(ref_rel) == 0
    abstained = (returned_total == 0) if is_negative_case else None
    false_positive_count = returned_total if is_negative_case else None
    false_positive = (returned_total > 0) if is_negative_case else None

    return {
        "deduplicated_ids": deduped,
        "returned_count": returned_total,
        "raw_duplicate_count": raw_duplicate_count,
        "precision_at_k": p_at_k,
        "recall_at_k": r_at_k,
        "judgment_coverage": judgment_coverage,
        "judged_returned_count": len(judged_returned),
        "unjudged_returned_count": len(explicit_unjudged),
        "known_relevance_policy": "unjudged_treated_as_nonrelevant_in_fixed_k",
        "exhaustive_negative": exhaustive_negative,
        "abstained": abstained,
        "false_positive": false_positive,
        "false_positive_count": false_positive_count,
    }
