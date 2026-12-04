"""Innovation Opportunity Discovery Engine: Graph & DB-driven hypothesis generation."""

import json
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.graph.manager import graph_manager
from app.models.database import (
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    KnowledgeGapModel,
    MathematicalModelModel,
)


class InnovationOpportunity:
    def __init__(
        self,
        title: str,
        problem: str,
        affected_product: str,
        affected_subsystem: str,
        components: List[str],
        materials: List[str],
        principles: List[str],
        candidate_intervention: str,
        supporting_models: List[str],
        advantages: List[str],
        trade_offs: List[str],
        evidence_basis: List[str],
        feasibility_notes: str,
        uncertainty_analysis: str,
        confidence: float = 0.75,
        hypothesis_status: str = "HYPOTHESIS_REQUIRING_VERIFICATION",
    ):
        self.title = title
        self.problem = problem
        self.affected_product = affected_product
        self.affected_subsystem = affected_subsystem
        self.components = components
        self.materials = materials
        self.principles = principles
        self.candidate_intervention = candidate_intervention
        self.supporting_models = supporting_models
        self.advantages = advantages
        self.trade_offs = trade_offs
        self.evidence_basis = evidence_basis
        self.feasibility_notes = feasibility_notes
        self.uncertainty_analysis = uncertainty_analysis
        self.confidence = confidence
        self.hypothesis_status = hypothesis_status

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "hypothesis_status": self.hypothesis_status,
            "problem": self.problem,
            "affected_product": self.affected_product,
            "affected_subsystem": self.affected_subsystem,
            "components": self.components,
            "materials": self.materials,
            "principles": self.principles,
            "candidate_intervention": self.candidate_intervention,
            "supporting_models": self.supporting_models,
            "advantages": self.advantages,
            "trade_offs": self.trade_offs,
            "evidence_basis": self.evidence_basis,
            "feasibility_notes": self.feasibility_notes,
            "uncertainty_analysis": self.uncertainty_analysis,
            "confidence": self.confidence,
        }


class InnovationDiscoveryEngine:
    """
    Discovers candidate engineering innovation hypotheses by analyzing the actual
    approved knowledge graph, shared component-material topologies, open gaps, and approved models.
    """

    def __init__(self, gm=graph_manager):
        self.gm = gm

    def discover_opportunities(
        self,
        domain_filter: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> List[InnovationOpportunity]:
        g = self.gm.graph
        opportunities: List[InnovationOpportunity] = []

        # Collect approved graph nodes grouped by layer
        products = [n for n, d in g.nodes(data=True) if "Product" in d.get("layer", "") and d.get("review_status", "APPROVED") == "APPROVED"]
        subsystems = [n for n, d in g.nodes(data=True) if "Subsystem" in d.get("layer", "") and d.get("review_status", "APPROVED") == "APPROVED"]
        components = [n for n, d in g.nodes(data=True) if "Component" in d.get("layer", "") and d.get("review_status", "APPROVED") == "APPROVED"]
        materials = [n for n, d in g.nodes(data=True) if "Material" in d.get("layer", "") and d.get("review_status", "APPROVED") == "APPROVED"]
        principles = [n for n, d in g.nodes(data=True) if "Principle" in d.get("layer", "") and d.get("review_status", "APPROVED") == "APPROVED"]

        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True

        try:
            approved_models = (
                db.query(MathematicalModelModel)
                .filter(MathematicalModelModel.review_status == "APPROVED")
                .all()
            )
            model_strs = [f"{m.model_name}: {m.equation}" for m in approved_models] or [
                "No approved quantitative models linked yet — manual validation required."
            ]

            # 1. Detect multi-material alternatives connected to the same component
            for comp in components:
                comp_materials = [
                    tgt for tgt in g.successors(comp)
                    if "Material" in g.nodes[tgt].get("layer", "")
                ]
                if len(comp_materials) >= 2:
                    parent_subs = [src for src in g.predecessors(comp) if "Subsystem" in g.nodes[src].get("layer", "")]
                    parent_prods = []
                    for sub in parent_subs:
                        parent_prods.extend([src for src in g.predecessors(sub) if "Product" in g.nodes[src].get("layer", "")])
                    comp_prins = [tgt for tgt in g.successors(comp) if "Principle" in g.nodes[tgt].get("layer", "")]

                    title = f"Material Substitution Analysis for {comp}: {' vs '.join(comp_materials[:3])}"
                    if domain_filter and domain_filter.lower() not in (title + " " + comp).lower():
                        continue
                    opportunities.append(
                        InnovationOpportunity(
                            title=title,
                            problem=f"{comp} currently maps to multiple candidate materials ({', '.join(comp_materials)}), creating performance/thermal trade-offs.",
                            affected_product=", ".join(parent_prods) or (products[0] if products else "Unlinked Product"),
                            affected_subsystem=", ".join(parent_subs) or "Unlinked Subsystem",
                            components=[comp],
                            materials=comp_materials,
                            principles=comp_prins or principles[:2],
                            candidate_intervention=f"Evaluate comparative substitution among {', '.join(comp_materials)} in {comp}.",
                            supporting_models=model_strs[:3],
                            advantages=["Derived directly from verified multi-material edges in approved knowledge graph."],
                            trade_offs=["Requires quantitative property comparison and operating-condition verification."],
                            evidence_basis=[f"Approved graph edges linking {comp} -> {m}" for m in comp_materials],
                            feasibility_notes="Hypothesis derived from approved graph structure; verify datasheet ratings before design changes.",
                            uncertainty_analysis="Quantitative delta depends on missing/pending property records.",
                            confidence=0.78,
                        )
                    )

            # 2. Detect cross-layer substitution candidates across unlinked materials in same graph
            if not opportunities and len(materials) >= 2:
                mat_list = materials[:3]
                opportunities.append(
                    InnovationOpportunity(
                        title=f"Cross-Material Performance Trade-Off Study: {' vs '.join(mat_list)}",
                        problem="Approved materials in graph lack direct comparative benchmarks across shared operating regimes.",
                        affected_product=products[0] if products else "Engineering System",
                        affected_subsystem=subsystems[0] if subsystems else "System Architecture",
                        components=components[:2],
                        materials=mat_list,
                        principles=principles[:2],
                        candidate_intervention=f"Benchmark {mat_list[0]} against {mat_list[1]} for thermal/electrical bottlenecks.",
                        supporting_models=model_strs[:2],
                        advantages=["Identifies unexplored cross-layer substitution candidates."],
                        trade_offs=["Missing verified property measurements must be collected first."],
                        evidence_basis=[f"Approved graph nodes: {', '.join(mat_list)}"],
                        feasibility_notes="Hypothesis generated from graph topology.",
                        uncertainty_analysis="Insufficient quantitative property coverage in current approved records.",
                        confidence=0.65,
                    )
                )

            # 3. Surface top open knowledge gaps as research-driven innovation opportunities
            open_gaps = (
                db.query(KnowledgeGapModel)
                .filter(KnowledgeGapModel.status.in_(["OPEN", "PLANNED"]))
                .order_by(KnowledgeGapModel.priority.asc())
                .limit(3)
                .all()
            )
            for gap in open_gaps:
                if domain_filter and domain_filter.lower() not in (gap.associated_entity + " " + gap.description).lower():
                    continue
                opportunities.append(
                    InnovationOpportunity(
                        title=f"Research Opportunity ({gap.gap_type}): {gap.associated_entity}",
                        problem=gap.description,
                        affected_product=products[0] if products else gap.associated_entity,
                        affected_subsystem=subsystems[0] if subsystems else "Cross-Layer",
                        components=[gap.associated_entity] if "Component" in gap.layer else [],
                        materials=[gap.associated_entity] if "Material" in gap.layer else [],
                        principles=[],
                        candidate_intervention=gap.research_objective,
                        supporting_models=model_strs[:1],
                        advantages=["Closes verified structural/evidence gap in the six-layer knowledge base."],
                        trade_offs=["Requires targeted document collection and human validation."],
                        evidence_basis=[f"KnowledgeGap ID {gap.id}: {gap.expected_information}"],
                        feasibility_notes="Actionable via Autonomous Research Control Center.",
                        uncertainty_analysis="Hypothesis pending source retrieval and human review.",
                        confidence=0.70,
                    )
                )
        finally:
            if close_db:
                db.close()

        return opportunities


innovation_engine = InnovationDiscoveryEngine()
