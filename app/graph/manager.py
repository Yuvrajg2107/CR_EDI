"""Knowledge Graph Manager: Dual-engine supporting Neo4j Cypher and local NetworkX/SQLite graph store."""

from typing import Any, Dict, List, Optional
import networkx as nx
from app.core.config import settings
from app.core.logging_config import logger


class KnowledgeGraphManager:
    """
    Constructs, synchronizes, and traverses the Six-Layer Engineering Knowledge Graph.
    By default enforces approved-only graph queries unless explicitly requested.
    """

    def __init__(self):
        self.graph = nx.DiGraph()
        self.neo4j_driver = None
        self._init_neo4j()

    def _init_neo4j(self):
        if settings.NEO4J_ENABLED:
            try:
                from neo4j import GraphDatabase
                self.neo4j_driver = GraphDatabase.driver(
                    settings.NEO4J_URI,
                    auth=(settings.NEO4J_USERNAME, settings.NEO4J_PASSWORD),
                )
                logger.info(f"Connected to Neo4j at {settings.NEO4J_URI}")
            except Exception as exc:
                logger.warning(f"Neo4j connection failed: {exc}. Running with local NetworkX graph engine.")
                self.neo4j_driver = None
        else:
            logger.info("Local in-memory & SQLite Knowledge Graph store active.")

    def clear(self) -> None:
        self.graph.clear()

    def add_entity(
        self,
        entity_id: str,
        name: str,
        layer: str,
        category: Optional[str] = None,
        description: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
        review_status: str = "APPROVED",
    ):
        """Add node to the graph representing an engineering entity in one of the 6 layers."""
        if not settings.ALLOW_UNVERIFIED_GRAPH_WRITES and review_status != "APPROVED":
            return

        self.graph.add_node(
            name,
            id=entity_id,
            layer=layer,
            category=category or "Uncategorized",
            description=description or "",
            properties=properties or {},
            review_status=review_status,
        )

        if self.neo4j_driver:
            try:
                with self.neo4j_driver.session() as session:
                    cypher = (
                        "MERGE (n:EngineeringEntity {name: $name}) "
                        "SET n.id = $id, n.layer = $layer, n.category = $category, "
                        "n.description = $description, n.review_status = $review_status"
                    )
                    session.run(
                        cypher,
                        name=name,
                        id=entity_id,
                        layer=layer,
                        category=category or "",
                        description=description or "",
                        review_status=review_status,
                    )
            except Exception as exc:
                logger.warning(f"Neo4j add_entity error: {exc}")

    def add_relationship(
        self,
        rel_id: str,
        source_name: str,
        target_name: str,
        predicate: str,
        explanation: Optional[str] = None,
        evidence_passage: Optional[str] = None,
        review_status: str = "APPROVED",
    ):
        """Add directed edge with controlled predicate and evidence."""
        if not settings.ALLOW_UNVERIFIED_GRAPH_WRITES and review_status != "APPROVED":
            return

        if not self.graph.has_node(source_name):
            self.graph.add_node(source_name, layer="Unknown", review_status=review_status)
        if not self.graph.has_node(target_name):
            self.graph.add_node(target_name, layer="Unknown", review_status=review_status)

        self.graph.add_edge(
            source_name,
            target_name,
            id=rel_id,
            predicate=predicate,
            explanation=explanation or "",
            evidence_passage=evidence_passage or "",
            review_status=review_status,
        )

        if self.neo4j_driver:
            try:
                with self.neo4j_driver.session() as session:
                    safe_pred = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in predicate.upper())
                    cypher = (
                        "MATCH (s:EngineeringEntity {name: $source}), (t:EngineeringEntity {name: $target}) "
                        f"MERGE (s)-[r:{safe_pred} {{id: $id}}]->(t) "
                        "SET r.explanation = $explanation, r.evidence = $evidence, r.review_status = $review_status"
                    )
                    session.run(
                        cypher,
                        source=source_name,
                        target=target_name,
                        id=rel_id,
                        explanation=explanation or "",
                        evidence=evidence_passage or "",
                        review_status=review_status,
                    )
            except Exception as exc:
                logger.warning(f"Neo4j add_relationship error: {exc}")

    def get_subgraph(
        self,
        center_node: Optional[str] = None,
        depth: int = 2,
        approved_only: bool = True,
    ) -> Dict[str, Any]:
        """Return nodes and edges formatted for frontend visualization and reasoning."""
        if center_node and self.graph.has_node(center_node):
            sub_nodes = {center_node}
            curr = {center_node}
            for _ in range(depth):
                nxt = set()
                for n in curr:
                    nxt.update(self.graph.successors(n))
                    nxt.update(self.graph.predecessors(n))
                sub_nodes.update(nxt)
                curr = nxt
            sub_g = self.graph.subgraph(sub_nodes)
        else:
            sub_g = self.graph

        nodes = []
        included_names = set()
        for n, data in sub_g.nodes(data=True):
            status = data.get("review_status", "APPROVED")
            if approved_only and status != "APPROVED":
                continue
            included_names.add(n)
            nodes.append({
                "id": n,
                "label": n,
                "entity_id": data.get("id", ""),
                "layer": data.get("layer", "Unknown"),
                "category": data.get("category", ""),
                "description": data.get("description", ""),
                "review_status": status,
            })

        edges = []
        for u, v, data in sub_g.edges(data=True):
            status = data.get("review_status", "APPROVED")
            if approved_only and (status != "APPROVED" or u not in included_names or v not in included_names):
                continue
            edges.append({
                "id": data.get("id", ""),
                "from": u,
                "to": v,
                "label": data.get("predicate", "connected_to"),
                "predicate": data.get("predicate", "connected_to"),
                "explanation": data.get("explanation", ""),
                "evidence": data.get("evidence_passage", ""),
                "review_status": status,
            })

        return {
            "nodes": nodes,
            "edges": edges,
            "stats": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
            },
        }

    def find_all_paths(self, source: str, target: str, max_length: int = 5) -> List[List[str]]:
        if not self.graph.has_node(source) or not self.graph.has_node(target):
            return []
        try:
            return list(nx.all_simple_paths(self.graph, source=source, target=target, cutoff=max_length))
        except Exception:
            return []


graph_manager = KnowledgeGraphManager()
