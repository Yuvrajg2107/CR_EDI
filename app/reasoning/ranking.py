"""Deterministic Versioned Path Ranking Policy (WP6 §12.3)."""

from typing import List
from app.reasoning.contracts import EpistemicStatus, ReasoningPath

RANKING_POLICY_VERSION = "provisional-deterministic-v1"

_EPISTEMIC_PRIORITY = {
    EpistemicStatus.SUPPORTED_CONDITIONAL: 0,
    EpistemicStatus.QUALITATIVE_SUPPORTED: 1,
    EpistemicStatus.PARTIALLY_UNRESOLVED: 2,
    EpistemicStatus.UNRESOLVED: 3,
    EpistemicStatus.INFEASIBLE: 4,
}


def rank_paths(paths: List[ReasoningPath]) -> List[ReasoningPath]:
    """
    Deterministic transparent ranking:
    1. Epistemic status (supported_conditional > qualitative_supported > partially_unresolved > unresolved > infeasible)
    2. Unresolved step count (ascending)
    3. Path length (ascending)
    4. Stable edge/entity ID tuple tie-breaker
    """
    ordered = sorted(
        paths,
        key=lambda p: (
            _EPISTEMIC_PRIORITY.get(p.epistemic_status, 99),
            p.unresolved_step_count,
            len(p.steps),
            tuple(p.relationship_ids),
            tuple(p.entity_ids),
        ),
    )
    for idx, p in enumerate(ordered, start=1):
        p.rank = idx
    return ordered

