"""NetworkX graph search baseline (directed/undirected BFS over KnowledgeSnapshot)."""

from __future__ import annotations

from collections import deque
import time
from typing import Any, Dict, List, Optional, Tuple
import networkx as nx

from app.reasoning.repository_adapter import KnowledgeSnapshot, SnapshotEdge
from evaluation.adapters.chainreaction import strip_reference_fields


def _build_nx_graph(snapshot: KnowledgeSnapshot, directed: bool = True) -> nx.Graph:
    """Build a NetworkX DiGraph or Graph from a KnowledgeSnapshot."""
    graph: nx.Graph = nx.DiGraph() if directed else nx.Graph()
    for eid, attrs in sorted(snapshot.entities_by_id.items()):
        graph.add_node(eid, **attrs)

    for edge in snapshot.edges:
        if edge.source_id not in graph:
            graph.add_node(edge.source_id, id=edge.source_id, name=edge.source_name)
        if edge.target_id not in graph:
            graph.add_node(edge.target_id, id=edge.target_id, name=edge.target_name)
        graph.add_edge(
            edge.source_id,
            edge.target_id,
            edge_id=edge.id,
            predicate=edge.predicate,
            relationship_type=edge.relationship_type,
            input_parameter_id=edge.input_parameter_id,
            output_parameter_id=edge.output_parameter_id,
            stored_source_id=edge.source_id,
            stored_target_id=edge.target_id,
        )
    return graph


def _resolve_entity_from_parameter(snapshot: KnowledgeSnapshot, parameter_id: Optional[str]) -> Optional[str]:
    if not parameter_id:
        return None
    for edge in snapshot.edges:
        if edge.input_parameter_id == parameter_id:
            return edge.source_id
        if edge.output_parameter_id == parameter_id:
            return edge.target_id
    for eid, props in sorted(snapshot.properties_by_entity.items()):
        for prop in props:
            if prop.get("id") == parameter_id or prop.get("property_name") == parameter_id:
                return eid
    return None


class NetworkSearchBaseline:
    """Deterministic NetworkX BFS/shortest-path baseline over KnowledgeSnapshot."""

    method_id: str = "network_search"

    def predict(
        self,
        scenario: Dict[str, Any],
        snapshot: KnowledgeSnapshot,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = dict(config or {})
        clean_scenario = strip_reference_fields(scenario)
        scenario_id = str(clean_scenario.get("scenario_id", "unknown"))
        direction = str(clean_scenario.get("direction", "forward")).lower()
        directed = bool(cfg.get("directed", True))
        max_hops = int(cfg.get("max_hops", clean_scenario.get("max_hops", 6)))
        max_paths = int(cfg.get("max_paths", clean_scenario.get("max_paths", 10)))

        graph = _build_nx_graph(snapshot, directed=directed)

        if direction == "backward":
            target = clean_scenario.get("target") or {}
            anchor_id = snapshot.resolve_entity_id(
                entity_id=target.get("entity_id") or clean_scenario.get("target_entity_id"),
                entity_name=target.get("entity_name") or clean_scenario.get("target_entity_name"),
            )
            if not anchor_id:
                anchor_id = _resolve_entity_from_parameter(
                    snapshot,
                    target.get("parameter_id") or clean_scenario.get("target_parameter_id"),
                )
        else:
            anchor_id = snapshot.resolve_entity_id(
                entity_id=clean_scenario.get("start_entity_id"),
                entity_name=clean_scenario.get("start_entity_name"),
            )
            if not anchor_id:
                anchor_id = _resolve_entity_from_parameter(
                    snapshot,
                    clean_scenario.get("start_parameter_id"),
                )

        if not anchor_id or anchor_id not in graph:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return {
                "scenario_id": scenario_id,
                "graph_snapshot_id": snapshot.snapshot_id,
                "direction": direction,
                "status": "unresolved",
                "epistemic_status": "unknown",
                "ranked_candidates": [],
                "paths": [],
                "search_truncated": False,
                "diagnostic": "anchor_entity_not_found",
                "runtime_ms": elapsed_ms,
            }

        # BFS collecting shortest paths to all reachable nodes within max_hops
        # Queue items: (current_node, node_path, edge_path, steps)
        queue: deque[Tuple[str, List[str], List[str], List[Dict[str, Any]]]] = deque()
        queue.append((anchor_id, [anchor_id], [], []))
        min_hops: Dict[str, int] = {anchor_id: 0}
        discovered_paths: List[Dict[str, Any]] = []
        search_truncated = False

        while queue:
            cur_node, node_path, edge_path, steps = queue.popleft()
            depth = len(edge_path)
            if depth >= max_hops:
                continue

            if directed:
                if direction == "backward":
                    # Traverse incoming edges toward target without reversing stored causal semantics
                    neighbors = sorted(graph.predecessors(cur_node))
                else:
                    neighbors = sorted(graph.successors(cur_node))
            else:
                neighbors = sorted(graph.neighbors(cur_node))

            for nbr in neighbors:
                if nbr in node_path:
                    continue
                if directed and direction == "backward":
                    edata = graph.get_edge_data(nbr, cur_node) or {}
                else:
                    edata = graph.get_edge_data(cur_node, nbr) or {}

                edge_id = str(edata.get("edge_id") or f"{cur_node}->{nbr}")
                new_depth = depth + 1
                if nbr not in min_hops or new_depth <= min_hops[nbr]:
                    min_hops[nbr] = new_depth

                # For backward, path is ordered from candidate source -> ... -> target anchor
                if direction == "backward":
                    new_node_path = [nbr] + node_path
                    new_edge_path = [edge_id] + edge_path
                    step_rec = {
                        "relationship_id": edge_id,
                        "from_entity_id": edata.get("stored_source_id", nbr),
                        "to_entity_id": edata.get("stored_target_id", cur_node),
                        "predicate": edata.get("predicate", ""),
                    }
                    new_steps = [step_rec] + steps
                else:
                    new_node_path = node_path + [nbr]
                    new_edge_path = edge_path + [edge_id]
                    step_rec = {
                        "relationship_id": edge_id,
                        "from_entity_id": edata.get("stored_source_id", cur_node),
                        "to_entity_id": edata.get("stored_target_id", nbr),
                        "predicate": edata.get("predicate", ""),
                    }
                    new_steps = steps + [step_rec]

                if len(discovered_paths) < max_paths:
                    discovered_paths.append(
                        {
                            "path_id": f"nx-path-{len(discovered_paths) + 1}",
                            "candidate_entity_id": nbr,
                            "hops": new_depth,
                            "entity_ids": new_node_path,
                            "node_ids": new_node_path,
                            "relationship_ids": new_edge_path,
                            "edge_ids": new_edge_path,
                            "steps": new_steps,
                        }
                    )
                else:
                    search_truncated = True

                queue.append((nbr, new_node_path, new_edge_path, new_steps))

        # Rank discovered paths deterministically by (hops, candidate_entity_id, path_id)
        discovered_paths.sort(key=lambda p: (p["hops"], p["candidate_entity_id"], p["path_id"]))
        for idx, p in enumerate(discovered_paths, start=1):
            p["rank"] = idx

        # Rank candidate entities by minimum hop count, tie-break by candidate_id
        candidate_hops = {eid: h for eid, h in min_hops.items() if eid != anchor_id}
        sorted_cands = sorted(candidate_hops.items(), key=lambda kv: (kv[1], kv[0]))
        ranked_candidates = [
            {
                "rank": idx,
                "candidate_id": eid,
                "entity_id": eid,
                "score": round(1.0 / (1.0 + float(hops)), 8),
                "metadata": {"min_hops": hops, "directed": directed},
            }
            for idx, (eid, hops) in enumerate(sorted_cands, start=1)
        ]

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "scenario_id": scenario_id,
            "graph_snapshot_id": snapshot.snapshot_id,
            "direction": direction,
            "status": "completed" if ranked_candidates else "unresolved",
            "epistemic_status": "unknown",
            "ranked_candidates": ranked_candidates,
            "paths": discovered_paths,
            "search_truncated": search_truncated,
            "runtime_ms": elapsed_ms,
        }
