"""Knowledge Gap Detection Engine: Identifies missing layers and formulates targeted feedback searches."""

from typing import List, Dict, Any
import networkx as nx
from app.graph.manager import graph_manager
from app.models.schemas import KnowledgeGap, SourceCategory
from app.core.logging_config import logger


class KnowledgeGapDetector:
    """Scans the Knowledge Graph for structural holes, missing layers, and ungrounded claims."""
    
    def __init__(self, gm=graph_manager):
        self.gm = gm

    def detect_gaps(self) -> List[KnowledgeGap]:
        g = self.gm.graph
        gaps: List[KnowledgeGap] = []
        
        for node, data in g.nodes(data=True):
            layer = data.get("layer", "")
            
            # Check Layer 1 (Product): Needs connected Layer 2 (Subsystem)
            if "Layer 1: Product" in layer or "Product" in layer:
                has_subsystem = any(
                    "Subsystem" in g.nodes[neighbor].get("layer", "")
                    for neighbor in nx.all_neighbors(g, node)
                ) if g.number_of_nodes() > 1 else False
                
                if not has_subsystem:
                    gaps.append(KnowledgeGap(
                        gap_type="MISSING_SUBSYSTEM_STRUCTURE",
                        entity_name=node,
                        layer=layer,
                        description=f"Product '{node}' has no defined engineering subsystems.",
                        targeted_search_queries=[
                            f"{node} subsystem architecture",
                            f"{node} system block diagram",
                            f"{node} power thermal control subsystem"
                        ],
                        recommended_categories=[
                            SourceCategory.CATEGORY_1_PAPERS.value,
                            SourceCategory.CATEGORY_4_REPORTS.value,
                            SourceCategory.CATEGORY_2_PATENTS.value
                        ]
                    ))

            # Check Layer 3 (Component): Needs connected Layer 4 (Material)
            elif "Layer 3: Component" in layer or "Component" in layer:
                has_material = any(
                    "Material" in g.nodes[neighbor].get("layer", "")
                    for neighbor in nx.all_neighbors(g, node)
                ) if g.number_of_nodes() > 1 else False
                
                if not has_material:
                    gaps.append(KnowledgeGap(
                        gap_type="MISSING_MATERIAL_COMPOSITION",
                        entity_name=node,
                        layer=layer,
                        description=f"Component '{node}' has no disclosed constituent materials.",
                        targeted_search_queries=[
                            f"{node} material composition",
                            f"{node} semiconductor substrate material",
                            f"{node} manufacturer datasheet materials"
                        ],
                        recommended_categories=[
                            SourceCategory.CATEGORY_3_DATASHEETS.value,
                            SourceCategory.CATEGORY_5_SCIENTIFIC.value
                        ]
                    ))

            # Check Layer 4 (Material): Needs connected Layer 5 (Principle) or Layer 6 (Model)
            elif "Layer 4: Material" in layer or "Material" in layer:
                has_principle = any(
                    ("Principle" in g.nodes[neighbor].get("layer", "") or "Model" in g.nodes[neighbor].get("layer", ""))
                    for neighbor in nx.all_neighbors(g, node)
                ) if g.number_of_nodes() > 1 else False
                
                if not has_principle:
                    gaps.append(KnowledgeGap(
                        gap_type="MISSING_GOVERNING_PRINCIPLES",
                        entity_name=node,
                        layer=layer,
                        description=f"Material '{node}' lacks linked governing physical principles or mathematical models.",
                        targeted_search_queries=[
                            f"{node} physical governing mechanism",
                            f"{node} bandgap recombination equation",
                            f"{node} thermal conductivity model"
                        ],
                        recommended_categories=[
                            SourceCategory.CATEGORY_5_SCIENTIFIC.value,
                            SourceCategory.CATEGORY_1_PAPERS.value
                        ]
                    ))

        # Check for ungrounded relationships
        for u, v, data in g.edges(data=True):
            if not data.get("evidence_passage"):
                gaps.append(KnowledgeGap(
                    gap_type="UNGROUNDED_RELATIONSHIP",
                    entity_name=f"{u} -> {v}",
                    layer="Relationship",
                    description=f"Relationship '{u} {data.get('predicate')} {v}' has no supporting evidence passage.",
                    targeted_search_queries=[f"{u} {data.get('predicate')} {v} experimental evidence"],
                    recommended_categories=[SourceCategory.CATEGORY_1_PAPERS.value]
                ))

        return gaps


gap_detector = KnowledgeGapDetector()

