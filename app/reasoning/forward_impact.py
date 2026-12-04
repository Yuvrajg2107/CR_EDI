"""Forward Engineering Impact Analysis Engine (causal directed traversal + DB-backed models)."""

from collections import deque
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.graph.manager import graph_manager
from app.models.database import ExtractedEntityModel, MathematicalModelModel
from app.models.schemas import ForwardImpactResult


# Predicates that propagate influence from source -> target when moving upward, vs target -> source
UPWARD_OUTGOING_PREDICATES = {
    "part_of", "drives", "controls", "influences", "produces", "enables",
    "emits", "absorbs", "converts", "transmits", "conducts", "dissipates_heat",
    "interacts_with", "connected_to",
}
UPWARD_INCOMING_PREDICATES = {
    "contains", "consists_of", "made_of", "fabricated_from", "governed_by",
    "constrained_by", "characterized_by", "is_modelled_by", "depends_on",
}

LAYER_RANK = {
    "Layer 1: Product": 1,
    "Layer 2: Subsystem": 2,
    "Layer 3: Component": 3,
    "Layer 4: Material": 4,
    "Layer 5: Physical/Chemical Principle": 5,
    "Layer 6: Mathematical Model": 6,
}


class ForwardImpactEngine:
    """
    Analyzes how a change at a lower layer (e.g., Material, Principle, Component)
    propagates upward along verified directional dependencies to Subsystems and Products.
    """

    def __init__(self, gm=graph_manager):
        self.gm = gm

    def _causal_upward_neighbors(self, node: str) -> List[Dict[str, Any]]:
        g = self.gm.graph
        cur_rank = LAYER_RANK.get(g.nodes[node].get("layer", ""), 99)
        nbrs: List[Dict[str, Any]] = []

        # Outgoing causal edges (e.g. Component part_of Subsystem, Material enables Component)
        for tgt in g.successors(node):
            edge = g.get_edge_data(node, tgt) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            pred = edge.get("predicate", "")
            tgt_rank = LAYER_RANK.get(g.nodes[tgt].get("layer", ""), 99)
            if pred in UPWARD_OUTGOING_PREDICATES or tgt_rank <= cur_rank:
                nbrs.append({"node": tgt, "edge": edge, "from": node, "to": tgt})

        # Incoming structural/dependency edges (e.g. Product contains Subsystem, Component made_of Material)
        for src in g.predecessors(node):
            edge = g.get_edge_data(src, node) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            pred = edge.get("predicate", "")
            src_rank = LAYER_RANK.get(g.nodes[src].get("layer", ""), 99)
            if pred in UPWARD_INCOMING_PREDICATES and src_rank <= cur_rank:
                nbrs.append({"node": src, "edge": edge, "from": node, "to": src})

        return nbrs

    def _fetch_approved_models(self, entity_names: Set[str], db: Optional[Session] = None) -> List[str]:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            ents = (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.name.in_(list(entity_names)), ExtractedEntityModel.review_status == "APPROVED")
                .all()
            )
            ent_ids = {e.id for e in ents}
            models = (
                db.query(MathematicalModelModel)
                .filter(MathematicalModelModel.review_status == "APPROVED")
                .all()
            )
            matched: List[str] = []
            lower_names = {n.lower() for n in entity_names}
            for m in models:
                if (m.entity_id and m.entity_id in ent_ids) or any(
                    word in (m.model_name + " " + (m.assumptions or "")).lower()
                    for name in lower_names
                    for word in name.split()
                    if len(word) > 3
                ):
                    matched.append(f"{m.model_name}: {m.equation}")
            return list(dict.fromkeys(matched))
        except Exception:
            return []
        finally:
            if close_db:
                db.close()

    def analyze_impact(
        self,
        starting_entity: str,
        property_change_description: str,
        db: Optional[Session] = None,
    ) -> ForwardImpactResult:
        g = self.gm.graph

        if not g.has_node(starting_entity):
            return ForwardImpactResult(
                starting_entity=starting_entity,
                starting_layer="Unknown (Not in approved graph)",
                parameter_or_property_change=property_change_description,
                propagation_paths=[],
                subsystem_impacts=[],
                product_performance_impacts=[],
                supporting_equations=[],
                evidence_trail=[],
            )

        start_layer = g.nodes[starting_entity].get("layer", "Unknown")
        propagation_paths: List[List[Dict[str, Any]]] = []
        affected_subsystems: Dict[str, Dict[str, Any]] = {}
        affected_products: Dict[str, Dict[str, Any]] = {}
        evidence_trail: List[Dict[str, Any]] = []
        visited_entities: Set[str] = {starting_entity}

        # Cycle-safe BFS up to depth 5
        queue = deque([(starting_entity, [], {starting_entity})])
        while queue and len(propagation_paths) < 10:
            curr, path_steps, seen = queue.popleft()
            curr_layer = g.nodes[curr].get("layer", "")

            if curr != starting_entity:
                if "Subsystem" in curr_layer and curr not in affected_subsystems:
                    affected_subsystems[curr] = {
                        "subsystem": curr,
                        "observed_impact": (
                            f"Affected by '{property_change_description}' in {starting_entity} "
                            f"across {len(path_steps)} verified transition(s)."
                        ),
                    }
                elif "Product" in curr_layer:
                    if path_steps:
                        propagation_paths.append(path_steps)
                    if curr not in affected_products:
                        affected_products[curr] = {
                            "product": curr,
                            "mechanism": f"Causal propagation from {starting_entity} via {len(path_steps)} verified edge(s).",
                            "confidence": 0.85,
                        }

            if len(path_steps) >= 5:
                continue

            for step in self._causal_upward_neighbors(curr):
                nxt = step["node"]
                if nxt in seen:
                    continue  # Cycle guard
                visited_entities.add(nxt)
                edge = step["edge"]
                ev_text = edge.get("evidence_passage", "")
                if ev_text:
                    evidence_trail.append({"link": f"{step['from']} -> {step['to']}", "passage": ev_text})
                new_step = {
                    "from": step["from"],
                    "to": step["to"],
                    "predicate": edge.get("predicate", "influences"),
                    "explanation": edge.get("explanation", ""),
                    "evidence": ev_text,
                }
                queue.append((nxt, path_steps + [new_step], seen | {nxt}))

        equations = self._fetch_approved_models(visited_entities, db=db)

        return ForwardImpactResult(
            starting_entity=starting_entity,
            starting_layer=start_layer,
            parameter_or_property_change=property_change_description,
            propagation_paths=propagation_paths[:5],
            subsystem_impacts=list(affected_subsystems.values()),
            product_performance_impacts=list(affected_products.values()),
            supporting_equations=equations,
            evidence_trail=evidence_trail[:10],
        )


forward_impact_engine = ForwardImpactEngine()
