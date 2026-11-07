"""Forward Engineering Impact Analysis Engine."""

from typing import List, Dict, Any, Optional
import networkx as nx
from app.graph.manager import graph_manager
from app.models.schemas import ForwardImpactResult
from app.core.logging_config import logger


class ForwardImpactEngine:
    """
    Simulates how an intervention or change in material properties, component specs,
    or mathematical parameters propagates upwards through subsystems to product performance.
    """
    
    def __init__(self, gm=graph_manager):
        self.gm = gm

    def analyze_impact(
        self,
        starting_entity: str,
        property_change_description: str
    ) -> ForwardImpactResult:
        g = self.gm.graph
        
        if not g.has_node(starting_entity):
            return ForwardImpactResult(
                starting_entity=starting_entity,
                starting_layer="Unknown",
                parameter_or_property_change=property_change_description,
                propagation_paths=[],
                subsystem_impacts=[],
                product_performance_impacts=[],
                supporting_equations=[],
                evidence_trail=[]
            )

        start_layer = g.nodes[starting_entity].get("layer", "Unknown")
        
        # Trace paths towards Layer 1 (Product)
        # Note: Depending on edge direction, traverse predecessors or successors
        propagation_paths = []
        affected_subsystems = []
        affected_products = []
        evidence_trail = []
        
        # Traverse connected components in undirected view or reverse directed view
        for target_node, target_data in g.nodes(data=True):
            if "Product" in target_data.get("layer", ""):
                try:
                    # Check both directions for causal propagation
                    paths = list(nx.all_simple_paths(g.to_undirected(), source=starting_entity, target=target_node, cutoff=4))
                    for p in paths[:3]:
                        formatted_path = []
                        for i in range(len(p) - 1):
                            u, v = p[i], p[i+1]
                            edge_data = g.get_edge_data(u, v) or g.get_edge_data(v, u) or {}
                            formatted_path.append({
                                "from": u,
                                "to": v,
                                "predicate": edge_data.get("predicate", "influences"),
                                "explanation": edge_data.get("explanation", ""),
                                "evidence": edge_data.get("evidence_passage", "")
                            })
                            if edge_data.get("evidence_passage"):
                                evidence_trail.append({
                                    "link": f"{u} -> {v}",
                                    "passage": edge_data.get("evidence_passage")
                                })
                        propagation_paths.append(formatted_path)
                        
                        affected_products.append({
                            "product": target_node,
                            "mechanism": f"Impact propagated from {starting_entity} via {len(p)-1} engineering transitions.",
                            "confidence": 0.88
                        })
                except Exception:
                    continue

            elif "Subsystem" in target_data.get("layer", ""):
                if nx.has_path(g.to_undirected(), starting_entity, target_node):
                    affected_subsystems.append({
                        "subsystem": target_node,
                        "observed_impact": f"Operational regime modified by changes in {starting_entity}."
                    })

        # Deduplicate
        unique_products = {p["product"]: p for p in affected_products}.values()
        unique_subsystems = {s["subsystem"]: s for s in affected_subsystems}.values()

        return ForwardImpactResult(
            starting_entity=starting_entity,
            starting_layer=start_layer,
            parameter_or_property_change=property_change_description,
            propagation_paths=propagation_paths[:5],
            subsystem_impacts=list(unique_subsystems),
            product_performance_impacts=list(unique_products),
            supporting_equations=[
                "Thermal Dissipation: P_diss = I^2 * R_ds(on)",
                "Junction Temperature: T_j = T_a + P_diss * (R_th_jc + R_th_cs + R_th_sa)",
                "Luminous Efficacy: eta_v = Phi_v / P_in"
            ],
            evidence_trail=evidence_trail[:10]
        )


forward_impact_engine = ForwardImpactEngine()
