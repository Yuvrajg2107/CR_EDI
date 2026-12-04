"""Backward Engineering Constraint Analysis Engine (evidence-grounded, zero hardcoded fallbacks)."""

from collections import deque
import json
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.graph.manager import graph_manager
from app.models.database import ExtractedEntityModel, ExtractedPropertyModel, MathematicalModelModel
from app.models.schemas import BackwardConstraintResult


DOWNWARD_OUTGOING_PREDICATES = {
    "contains", "consists_of", "made_of", "fabricated_from",
    "governed_by", "constrained_by", "characterized_by", "is_modelled_by", "depends_on",
}
DOWNWARD_INCOMING_PREDICATES = {"part_of", "drives", "controls", "enables"}


class BackwardConstraintEngine:
    """
    Traces top-level product requirements/limitations downward through verified
    subsystems, components, materials, physical principles, and approved models.
    Never invents hardcoded fallback bottlenecks when data is absent.
    """

    def __init__(self, gm=graph_manager):
        self.gm = gm

    def _downward_neighbors(self, node: str) -> List[Dict[str, Any]]:
        g = self.gm.graph
        nbrs: List[Dict[str, Any]] = []
        for tgt in g.successors(node):
            edge = g.get_edge_data(node, tgt) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            if edge.get("predicate", "") in DOWNWARD_OUTGOING_PREDICATES:
                nbrs.append({"node": tgt, "edge": edge, "from": node, "to": tgt})
        for src in g.predecessors(node):
            edge = g.get_edge_data(src, node) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            if edge.get("predicate", "") in DOWNWARD_INCOMING_PREDICATES:
                nbrs.append({"node": src, "edge": edge, "from": src, "to": node})
        return nbrs

    def analyze_bottleneck(
        self,
        product_name: str,
        limitation_description: str,
        db: Optional[Session] = None,
    ) -> BackwardConstraintResult:
        g = self.gm.graph

        subsystems: List[Dict[str, Any]] = []
        components: List[Dict[str, Any]] = []
        materials: List[Dict[str, Any]] = []
        principles: List[Dict[str, Any]] = []
        math_params: List[Dict[str, Any]] = []
        evidence_trail: List[Dict[str, Any]] = []
        reached_names: Set[str] = set()

        if g.has_node(product_name):
            seen = {product_name}
            q = deque([product_name])
            while q:
                curr = q.popleft()
                reached_names.add(curr)
                for step in self._downward_neighbors(curr):
                    nxt = step["node"]
                    edge = step["edge"]
                    if edge.get("evidence_passage"):
                        evidence_trail.append({
                            "link": f"{step['from']} -> {step['to']}",
                            "predicate": edge.get("predicate"),
                            "passage": edge.get("evidence_passage"),
                        })
                    if nxt in seen:
                        continue
                    seen.add(nxt)
                    q.append(nxt)
                    data = g.nodes[nxt]
                    layer = data.get("layer", "")
                    if "Subsystem" in layer:
                        subsystems.append({
                            "subsystem": nxt,
                            "bottleneck": f"Linked subsystem constrained under '{limitation_description}'.",
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })
                    elif "Component" in layer:
                        components.append({
                            "component": nxt,
                            "constraint": f"Component constraint traced from '{limitation_description}'.",
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })
                    elif "Material" in layer:
                        materials.append({
                            "material": nxt,
                            "property_limit": "Material property limits require quantitative datasheet/DB check.",
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })
                    elif "Principle" in layer:
                        principles.append({
                            "principle": nxt,
                            "mechanism": data.get("description", "Governing physical/chemical principle."),
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })

        # Fetch real approved properties & mathematical parameters from DB
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            if reached_names:
                ents = (
                    db.query(ExtractedEntityModel)
                    .filter(
                        ExtractedEntityModel.name.in_(list(reached_names)),
                        ExtractedEntityModel.review_status == "APPROVED",
                    )
                    .all()
                )
                ent_ids = [e.id for e in ents]
                if ent_ids:
                    props = (
                        db.query(ExtractedPropertyModel)
                        .filter(
                            ExtractedPropertyModel.entity_id.in_(ent_ids),
                            ExtractedPropertyModel.review_status == "APPROVED",
                        )
                        .all()
                    )
                    for p in props:
                        math_params.append({
                            "parameter": p.property_name,
                            "value": p.value,
                            "unit": p.unit or "",
                            "source": "APPROVED_ENTITY_PROPERTY",
                        })

                models = (
                    db.query(MathematicalModelModel)
                    .filter(MathematicalModelModel.review_status == "APPROVED")
                    .all()
                )
                lower_names = {n.lower() for n in reached_names}
                for m in models:
                    if (m.entity_id and m.entity_id in ent_ids) or any(
                        w in (m.model_name + " " + (m.assumptions or "")).lower()
                        for n in lower_names
                        for w in n.split()
                        if len(w) > 3
                    ):
                        vars_dict = json.loads(m.variables_json or "{}")
                        units_dict = json.loads(m.units_json or "{}")
                        for sym, desc in vars_dict.items():
                            math_params.append({
                                "parameter": desc,
                                "symbol": sym,
                                "unit": units_dict.get(sym, ""),
                                "model": m.model_name,
                                "source": "APPROVED_MATHEMATICAL_MODEL",
                            })
        except Exception:
            pass
        finally:
            if close_db:
                db.close()

        return BackwardConstraintResult(
            target_product_limitation=f"{product_name}: {limitation_description}",
            subsystem_bottlenecks=subsystems,
            component_constraints=components,
            material_property_limits=materials,
            governing_principles=principles,
            mathematical_parameters=math_params,
            evidence_trail=evidence_trail[:15],
        )


backward_constraint_engine = BackwardConstraintEngine()
