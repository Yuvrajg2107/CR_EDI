"""Link prediction baseline (Jaccard, Common Neighbors, Adamic-Adar) + leakage audit."""

from __future__ import annotations

import math
import time
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Union
import networkx as nx

from app.reasoning.repository_adapter import KnowledgeSnapshot
from evaluation.adapters.chainreaction import strip_reference_fields
from evaluation.baselines.network_search import _resolve_entity_from_parameter

EdgeLike = Union[Tuple[str, str], List[str], Dict[str, Any]]


def _normalize_edge(edge: EdgeLike) -> Tuple[str, str, Optional[str]]:
    if isinstance(edge, (tuple, list)):
        if len(edge) < 2:
            raise ValueError(f"Edge tuple/list must have at least 2 elements: {edge!r}")
        return str(edge[0]), str(edge[1]), None
    if isinstance(edge, dict):
        u = edge.get("source_id") or edge.get("u") or edge.get("from_entity_id") or edge.get("from")
        v = edge.get("target_id") or edge.get("v") or edge.get("to_entity_id") or edge.get("to")
        eid = edge.get("id") or edge.get("edge_id") or edge.get("relationship_id")
        if u is None or v is None:
            raise ValueError(f"Edge dict missing endpoints: {edge!r}")
        return str(u), str(v), (str(eid) if eid is not None else None)
    raise TypeError(f"Unsupported edge representation: {type(edge).__name__}")


def audit_held_out_leakage(
    train_edges: Iterable[EdgeLike],
    held_out_edges: Iterable[EdgeLike],
) -> Dict[str, Any]:
    """Verify held-out edges and their inverse/duplicate encodings are absent from train_edges (T36)."""
    train_undirected: Set[frozenset[str]] = set()
    train_ids: Set[str] = set()
    for e in train_edges:
        u, v, eid = _normalize_edge(e)
        train_undirected.add(frozenset((u, v)))
        if eid:
            train_ids.add(eid)

    leaked: List[Dict[str, Any]] = []
    checked_count = 0
    for e in held_out_edges:
        checked_count += 1
        u, v, eid = _normalize_edge(e)
        pair = frozenset((u, v))
        reasons: List[str] = []
        if pair in train_undirected:
            reasons.append("endpoint_or_inverse_present")
        if eid and eid in train_ids:
            reasons.append("edge_id_present")
        if reasons:
            leaked.append(
                {
                    "source_id": u,
                    "target_id": v,
                    "edge_id": eid,
                    "reasons": reasons,
                }
            )

    return {
        "leakage_detected": len(leaked) > 0,
        "leaked_edges": leaked,
        "checked_count": checked_count,
    }


def _build_undirected_projection(snapshot: KnowledgeSnapshot) -> nx.Graph:
    graph = nx.Graph()
    for eid, attrs in sorted(snapshot.entities_by_id.items()):
        graph.add_node(eid, **attrs)
    for edge in snapshot.edges:
        if edge.source_id not in graph:
            graph.add_node(edge.source_id, id=edge.source_id, name=edge.source_name)
        if edge.target_id not in graph:
            graph.add_node(edge.target_id, id=edge.target_id, name=edge.target_name)
        graph.add_edge(edge.source_id, edge.target_id, edge_id=edge.id)
    return graph


def _score_pair(
    graph: nx.Graph,
    u: str,
    v: str,
    scorer: str,
) -> Tuple[float, Optional[str]]:
    if u not in graph or v not in graph:
        return 0.0, "no_neighborhood"

    nu = set(graph.neighbors(u))
    nv = set(graph.neighbors(v))
    if not nu or not nv:
        return 0.0, "no_neighborhood"

    common = nu & nv
    if scorer == "common_neighbors":
        return float(len(common)), None
    if scorer == "jaccard":
        union = nu | nv
        if not union:
            return 0.0, "no_neighborhood"
        return float(len(common)) / float(len(union)), None
    if scorer == "adamic_adar":
        total = 0.0
        for w in common:
            deg = graph.degree(w)
            if deg > 1:
                total += 1.0 / math.log(float(deg))
        return total, None
    raise ValueError(f"Unsupported link prediction scorer: {scorer!r}")


class LinkPredictionBaseline:
    """Undirected NetworkX link prediction baseline (Jaccard, Common Neighbors, Adamic-Adar)."""

    method_id: str = "link_prediction"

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
        scorer = str(cfg.get("scorer", clean_scenario.get("scorer", "jaccard"))).lower()

        graph = _build_undirected_projection(snapshot)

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

        if not anchor_id or anchor_id not in graph or graph.degree(anchor_id) == 0:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return {
                "scenario_id": scenario_id,
                "graph_snapshot_id": snapshot.snapshot_id,
                "direction": direction,
                "scorer": scorer,
                "status": "unresolved",
                "epistemic_status": "unknown",
                "ranked_candidates": [],
                "paths": [],
                "path_metrics_applicable": False,
                "diagnostic": "no_neighborhood",
                "runtime_ms": elapsed_ms,
            }

        candidate_ids = clean_scenario.get("candidate_ids") or [
            eid for eid in sorted(graph.nodes()) if eid != anchor_id
        ]

        scored: List[Tuple[str, float, Optional[str]]] = []
        no_nbr_count = 0
        for cid in candidate_ids:
            if cid == anchor_id:
                continue
            score, diag = _score_pair(graph, anchor_id, str(cid), scorer)
            if diag == "no_neighborhood":
                no_nbr_count += 1
            scored.append((str(cid), score, diag))

        scored.sort(key=lambda item: (-item[1], item[0]))

        ranked_candidates: List[Dict[str, Any]] = []
        for idx, (cid, score, diag) in enumerate(scored, start=1):
            meta: Dict[str, Any] = {"scorer": scorer}
            if diag:
                meta["diagnostic"] = diag
            ranked_candidates.append(
                {
                    "rank": idx,
                    "candidate_id": cid,
                    "entity_id": cid,
                    "score": round(float(score), 8),
                    "metadata": meta,
                }
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        overall_diag = "no_neighborhood" if (scored and no_nbr_count == len(scored)) else None
        return {
            "scenario_id": scenario_id,
            "graph_snapshot_id": snapshot.snapshot_id,
            "direction": direction,
            "scorer": scorer,
            "status": "completed",
            "epistemic_status": "unknown",
            "ranked_candidates": ranked_candidates,
            "paths": [],
            "path_metrics_applicable": False,
            "diagnostic": overall_diag,
            "runtime_ms": elapsed_ms,
        }
