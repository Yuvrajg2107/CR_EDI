"""Baseline unit tests (T32-T36)."""

import math
from app.reasoning.repository_adapter import KnowledgeSnapshot, SnapshotEdge
from evaluation.baselines.link_prediction import LinkPredictionBaseline, audit_held_out_leakage
from evaluation.baselines.network_search import NetworkSearchBaseline
from evaluation.baselines.patent_similarity import PatentSimilarityBaseline


def test_t32_t33_jaccard_and_empty_neighborhood():
    snap = KnowledgeSnapshot(
        snapshot_id="snap-test",
        approved_only=True,
        entities_by_id={
            "u": {"id": "u", "name": "U"},
            "v": {"id": "v", "name": "V"},
            "a": {"id": "a", "name": "A"},
            "b": {"id": "b", "name": "B"},
            "c": {"id": "c", "name": "C"},
            "iso": {"id": "iso", "name": "Isolated"},
        },
        edges=[
            SnapshotEdge(id="e1", source_id="u", source_name="U", target_id="a", target_name="A", predicate="p"),
            SnapshotEdge(id="e2", source_id="u", source_name="U", target_id="b", target_name="B", predicate="p"),
            SnapshotEdge(id="e3", source_id="v", source_name="V", target_id="b", target_name="B", predicate="p"),
            SnapshotEdge(id="e4", source_id="v", source_name="V", target_id="c", target_name="C", predicate="p"),
        ],
    )
    lp = LinkPredictionBaseline()
    out = lp.predict({"scenario_id": "s1", "direction": "forward", "start_entity_id": "u"}, snap, config={"metric": "jaccard"})
    scores = {r["candidate_id"]: r["score"] for r in out["ranked_candidates"]}
    # N(u)={a,b}, N(v)={b,c} -> Jaccard = 1/3
    assert math.isclose(scores["v"], 1 / 3, rel_tol=1e-7)

    # T33: empty neighborhood -> 0.0 with no_neighborhood diagnostic
    out_iso = lp.predict({"scenario_id": "s2", "direction": "forward", "start_entity_id": "iso"}, snap, config={"metric": "jaccard"})
    assert all(r["score"] == 0.0 for r in out_iso["ranked_candidates"])


def test_t34_network_two_hop_shortest_path():
    snap = KnowledgeSnapshot(
        snapshot_id="snap-net",
        approved_only=True,
        entities_by_id={
            "n1": {"id": "n1", "name": "N1"},
            "n2": {"id": "n2", "name": "N2"},
            "n3": {"id": "n3", "name": "N3"},
        },
        edges=[
            SnapshotEdge(id="e12", source_id="n1", source_name="N1", target_id="n2", target_name="N2", predicate="causes"),
            SnapshotEdge(id="e23", source_id="n2", source_name="N2", target_id="n3", target_name="N3", predicate="causes"),
        ],
    )
    ns = NetworkSearchBaseline()
    out = ns.predict({"scenario_id": "s1", "direction": "forward", "start_entity_id": "n1", "max_hops": 4}, snap)
    cands = [r["candidate_id"] for r in out["ranked_candidates"]]
    assert cands == ["n2", "n3"]
    p2 = [p for p in out["paths"] if p["entity_ids"][-1] == "n3"][0]
    assert p2["entity_ids"] == ["n1", "n2", "n3"]
    assert p2["relationship_ids"] == ["e12", "e23"]


def test_t35_patent_similarity_deduplicates_candidates():
    docs = [
        {"doc_id": "d1", "patent_family_id": "F1", "title": "InGaN Blue LED Chip", "abstract": "Blue LED photon emission"},
        {"doc_id": "d2", "patent_family_id": "F2", "title": "InGaN Blue LED Package", "abstract": "Blue LED white lighting"},
    ]
    mapping = [
        {"doc_id": "d1", "candidate_ids": ["cand.led"]},
        {"doc_id": "d2", "candidate_ids": ["cand.led"]},
    ]
    ps = PatentSimilarityBaseline(corpus_docs=docs, candidate_mapping=mapping)
    out = ps.predict({"scenario_id": "s1", "query_text": "Blue LED InGaN"})
    cids = [r["candidate_id"] for r in out["ranked_candidates"]]
    assert cids.count("cand.led") == 1
    assert out["path_metrics_applicable"] is False


def test_t36_held_out_leakage_audit():
    train = [{"source_id": "A", "target_id": "B", "predicate": "causes"}]
    held_out = [{"source_id": "B", "target_id": "A", "predicate": "causes"}]
    audit = audit_held_out_leakage(train, held_out)
    assert audit["leakage_detected"] is True
    assert len(audit["leaked_edges"]) == 1
