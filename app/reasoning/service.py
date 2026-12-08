"""Reasoning Orchestrator Service & Evaluation Export Helper (WP7 / M5)."""

from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.reasoning.backward_constraint import backward_constraint_engine
from app.reasoning.contracts import (
    ReasoningBackwardRequest,
    ReasoningForwardRequest,
    ReasoningResult,
)
from app.reasoning.forward_impact import forward_impact_engine
from app.reasoning.repository_adapter import KnowledgeSnapshot, load_db_snapshot


class ReasoningService:
    """Provider-independent orchestrator for forward, backward, and evaluation-ready reasoning."""

    def run_forward(
        self,
        request: ReasoningForwardRequest,
        db: Optional[Session] = None,
        snapshot: Optional[KnowledgeSnapshot] = None,
    ) -> ReasoningResult:
        snap = snapshot or load_db_snapshot(db, approved_only=request.approved_only)
        return forward_impact_engine.analyze_quantitative(request, snap)

    def run_backward(
        self,
        request: ReasoningBackwardRequest,
        db: Optional[Session] = None,
        snapshot: Optional[KnowledgeSnapshot] = None,
    ) -> ReasoningResult:
        snap = snapshot or load_db_snapshot(db, approved_only=request.approved_only)
        return backward_constraint_engine.analyze_quantitative(request, snap)

    @staticmethod
    def to_evaluation_export(result: ReasoningResult) -> Dict[str, Any]:
        """Produce a clean, machine-readable evaluation export for Student 2 metrics."""
        return result.model_dump(mode="json")


reasoning_service = ReasoningService()

