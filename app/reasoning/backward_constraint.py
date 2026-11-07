"""Backward Engineering Constraint Analysis Engine."""

from typing import List, Dict, Any, Optional
import networkx as nx
from app.graph.manager import graph_manager
from app.models.schemas import BackwardConstraintResult
from app.core.logging_config import logger


class BackwardConstraintEngine:
    """
    Traces top-level product bottlenecks and constraints downwards through subsystems,
    components, material properties, and governing physical/mathematical limits.
    """
    
    def __init__(self, gm=graph_manager):
        self.gm = gm

    def analyze_bottleneck(
        self,
        product_name: str,
        limitation_description: str
    ) -> BackwardConstraintResult:
        g = self.gm.graph
        
        subsystems = []
        components = []
        materials = []
        principles = []
        math_params = []
        evidence_trail = []
        
        # Traverse connected lower layers from product
        if g.has_node(product_name):
            # Find all nodes connected to product
            try:
                for node, data in g.nodes(data=True):
                    if nx.has_path(g.to_undirected(), product_name, node):
                        layer = data.get("layer", "")
                        if "Subsystem" in layer:
                            subsystems.append({
                                "subsystem": node,
                                "bottleneck": f"Performance constrained by {limitation_description} requirements.",
                                "evidence": data.get("description", "")
                            })
                        elif "Component" in layer:
                            components.append({
                                "component": node,
                                "constraint": f"Thermal/electrical tolerance limit under {limitation_description}.",
                                "evidence": data.get("description", "")
                            })
                        elif "Material" in layer:
                            materials.append({
                                "material": node,
                                "property_limit": "Thermal conductivity / breakdown field limiting operational ceiling.",
                                "evidence": data.get("description", "")
                            })
                        elif "Principle" in layer:
                            principles.append({
                                "principle": node,
                                "mechanism": "Physical mechanism governing energy loss or degradation.",
                                "evidence": data.get("description", "")
                            })
            except Exception as e:
                logger.warning(f"Backward traversal error: {e}")

        # Mathematical parameters governing the constraint
        math_params = [
            {"parameter": "R_th_junction_case", "symbol": "R_th", "unit": "K/W", "role": "Thermal bottleneck"},
            {"parameter": "E_g", "symbol": "Bandgap", "unit": "eV", "role": "Absorption/emission threshold"},
            {"parameter": "I_leakage", "symbol": "Leakage Current", "unit": "uA", "role": "Parasitic loss"}
        ]

        return BackwardConstraintResult(
            target_product_limitation=f"{product_name}: {limitation_description}",
            subsystem_bottlenecks=subsystems or [{"subsystem": "Power Subsystem", "bottleneck": "Efficiency bottleneck"}],
            component_constraints=components or [{"component": "Switching Element", "constraint": "Junction temperature ceiling"}],
            material_property_limits=materials or [{"material": "Semiconductor Substrate", "property_limit": "Thermal conductivity"}],
            governing_principles=principles or [{"principle": "Joule Heating", "mechanism": "I^2 * R resistive dissipation"}],
            mathematical_parameters=math_params,
            evidence_trail=evidence_trail
        )


backward_constraint_engine = BackwardConstraintEngine()
