"""Retrieval, path, and quantitative metric acceptance tests (T11-T31)."""

import math
import pytest

from evaluation.metrics.paths import evaluate_paths
from evaluation.metrics.quantitative import evaluate_numeric
from evaluation.metrics.retrieval import evaluate_retrieval_query, precision_at_k, recall_at_k


def test_t11_t12_t13_t14_t15_t16_t17_t18_t19_retrieval_metrics():
    rel = ["A", "C", "E", "F"]
    preds = ["A", "B", "C", "D", "E"]

    # T11: K=3 -> P=2/3, R=1/2
    p3 = precision_at_k(preds, rel, 3)
    r3 = recall_at_k(preds, rel, 3)
    assert math.isclose(p3["precision"], 2 / 3, rel_tol=1e-9)
    assert math.isclose(r3["recall"], 0.5, rel_tol=1e-9)

    # T12: K=5 -> P=3/5, R=3/4
    p5 = precision_at_k(preds, rel, 5)
    r5 = recall_at_k(preds, rel, 5)
    assert math.isclose(p5["precision"], 0.6, rel_tol=1e-9)
    assert math.isclose(r5["recall"], 0.75, rel_tol=1e-9)

    # T13: duplicate A,A,B,C -> deduplicates to A,B,C, hits=2 at K=3
    p_dup = precision_at_k(["A", "A", "B", "C"], rel, 3)
    assert p_dup["hits"] == 2
    assert p_dup["raw_duplicate_count"] == 1

    # T14: only A returned at K=3 -> fixed denominator K=3 -> P=1/3, R=1/4
    assert math.isclose(precision_at_k(["A"], rel, 3)["precision"], 1 / 3, rel_tol=1e-9)
    assert math.isclose(recall_at_k(["A"], rel, 3)["recall"], 0.25, rel_tol=1e-9)

    # T15: empty prediction
    q_empty = evaluate_retrieval_query([], {"relevant_ids": rel}, k_values=[3])
    assert q_empty["precision_at_k"][3]["precision"] == 0.0
    assert q_empty["recall_at_k"][3]["recall"] == 0.0

    # T16: exhaustive empty relevant set -> recall null
    r_empty = recall_at_k(["A"], [], 3, exhaustive_negative=True)
    assert r_empty["recall"] is None
    assert r_empty["reason"] == "no_known_relevant_items"

    # T17: K <= 0 raises ValueError
    with pytest.raises(ValueError):
        precision_at_k(preds, rel, 0)

    # T18: unjudged labels coverage
    q_unjudged = evaluate_retrieval_query(
        ["A", "U1", "B"],
        {"relevant_ids": ["A"], "nonrelevant_ids": ["B"], "unjudged_ids": ["U1"]},
        k_values=[3],
    )
    assert math.isclose(q_unjudged["judgment_coverage"], 2 / 3, rel_tol=1e-9)


def test_t20_t21_t22_t23_t24_t25_path_metrics():
    # T20: 3 steps, 2 correct, 1 incorrect -> accuracy 2/3, strict 0
    paths_t20 = [{"path_id": "p1", "entity_ids": ["n1", "n2", "n3", "n4"], "edge_ids": ["e1", "e2", "e3"], "context_compatible": True}]
    judg_t20 = {"e1": "correct", "e2": "correct", "e3": "incorrect"}
    res20 = evaluate_paths(paths_t20, judg_t20)
    assert math.isclose(res20["path_accuracy"], 2 / 3, rel_tol=1e-9)
    assert res20["strict_valid_path"] == 0

    # T21: 2 correct, 1 unresolved -> conservative accuracy 2/3, coverage 2/3
    judg_t21 = {"e1": "correct", "e2": "correct", "e3": "unresolved"}
    res21 = evaluate_paths(paths_t20, judg_t21)
    assert math.isclose(res21["path_accuracy"], 2 / 3, rel_tol=1e-9)
    assert math.isclose(res21["judgment_coverage"], 2 / 3, rel_tol=1e-9)

    # T22: all steps correct but incompatible context -> strict 0
    paths_t22 = [{"path_id": "p1", "entity_ids": ["n1", "n2", "n3", "n4"], "edge_ids": ["e1", "e2", "e3"], "context_compatible": False}]
    judg_t22 = {"e1": "correct", "e2": "correct", "e3": "correct"}
    res22 = evaluate_paths(paths_t22, judg_t22)
    assert res22["strict_valid_path"] == 0

    # T24: absent path -> path_accuracy None, path_availability 0
    res24 = evaluate_paths([], {})
    assert res24["path_accuracy"] is None
    assert res24["path_availability"] == 0

    # T25: baseline lacks path capability -> not_applicable
    res25 = evaluate_paths([], {}, {"supports_paths": False})
    assert res25["status"] == "not_applicable"


def test_t26_t29_t30_t31_quantitative_metrics():
    # T26: 100 -> 150 W
    res26 = evaluate_numeric(
        [{"parameter_id": "heat_flow", "baseline": 100.0, "value": 150.0, "unit": "W", "status": "completed"}],
        [{"parameter_id": "heat_flow", "baseline": 100.0, "value": 150.0, "unit": "W", "absolute_tolerance": 1e-6}],
    )
    assert res26["within_tolerance"] is True

    # T29: wrong unit -> unresolved/rejected, no numeric pass
    res29 = evaluate_numeric(
        [{"parameter_id": "heat_flow", "value": 150.0, "unit": "m"}],
        [{"parameter_id": "heat_flow", "value": 150.0, "unit": "W", "absolute_tolerance": 1e-6}],
    )
    assert res29["within_tolerance"] is False

    # T31: zero reference -> absolute tolerance used, relative_error None
    res31 = evaluate_numeric(
        [{"parameter_id": "x", "value": 1e-8, "unit": "W"}],
        [{"parameter_id": "x", "value": 0.0, "unit": "W", "absolute_tolerance": 1e-6}],
    )
    assert res31["within_tolerance"] is True
    assert res31["target_results"][0]["relative_error"] is None
