"""Idempotent script to merge reviewed evaluation snapshot records into live chainreaction.db."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def seed_snapshot(
    db_path: str = "chainreaction.db",
    snapshot_path: str = "datasets/evaluation/graph_snapshot/approved_graph_snapshot.json",
    evidence_path: str = "datasets/evaluation/evidence.jsonl",
    sources_path: str = "datasets/evaluation/sources.jsonl",
) -> dict:
    snap = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    sources = {}
    if Path(sources_path).exists():
        for line in Path(sources_path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                s = json.loads(line)
                sources[s["source_id"]] = s

    evidences = []
    if Path(evidence_path).exists():
        for line in Path(evidence_path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                evidences.append(json.loads(line))

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    counts = {"entities_added": 0, "edges_added": 0, "models_added": 0, "evidence_added": 0}

    raw_entities = snap.get("entities") or list((snap.get("entities_by_id") or {}).values())
    for ent in raw_entities:
        eid = ent["id"]
        if cur.execute("SELECT 1 FROM extracted_entities WHERE id=?", (eid,)).fetchone():
            continue
        cur.execute(
            """
            INSERT INTO extracted_entities
            (id, layer, name, normalized_name, category, description, aliases_json,
             confidence, review_status, created_at, extraction_method, approved_by, approved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                eid,
                ent.get("layer", "Layer 3: Component"),
                ent["name"],
                ent["name"].strip().lower(),
                ent.get("category", "Engineering"),
                ent.get("description", ""),
                json.dumps([]),
                0.95,
                ent.get("review_status", "APPROVED"),
                now,
                "student2_curated_snapshot",
                "student2_review",
                now,
            ),
        )
        counts["entities_added"] += 1

    for edge in snap.get("edges", []):
        rid = edge["id"]
        if cur.execute("SELECT 1 FROM extracted_relationships WHERE id=?", (rid,)).fetchone():
            continue
        cur.execute(
            """
            INSERT INTO extracted_relationships
            (id, source_entity_id, target_entity_id, predicate, direction, explanation,
             relationship_type, confidence, review_status, created_at, extraction_method, approved_by, approved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid,
                edge["source_id"],
                edge["target_id"],
                edge["predicate"],
                "OUTGOING",
                edge.get("explanation", ""),
                edge.get("relationship_type", "CAUSAL"),
                0.95,
                edge.get("review_status", "APPROVED"),
                now,
                "student2_curated_snapshot",
                "student2_review",
                now,
            ),
        )
        counts["edges_added"] += 1

    raw_models = snap.get("models", {})
    model_list = raw_models.values() if isinstance(raw_models, dict) else raw_models
    for m in model_list:
        mid = m["model_id"]
        if cur.execute("SELECT 1 FROM mathematical_models WHERE id=?", (mid,)).fetchone():
            continue
        vars_dict = {inp["symbol"]: inp.get("description", inp["parameter_id"]) for inp in m.get("inputs", [])}
        vars_dict[m["output"]["symbol"]] = m["output"].get("description", m["output"]["parameter_id"])
        units_dict = {inp["symbol"]: inp.get("unit", "dimensionless") for inp in m.get("inputs", [])}
        units_dict[m["output"]["symbol"]] = m["output"].get("unit", "dimensionless")
        cur.execute(
            """
            INSERT INTO mathematical_models
            (id, model_name, equation, notation, variables_json, units_json, parameters_json,
             assumptions, boundary_conditions, validity_range, model_type, confidence, review_status,
             created_at, extraction_method, approved_by, approved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mid,
                m.get("model_name", mid),
                m.get("expression", ""),
                m.get("rhs_expression", ""),
                json.dumps(vars_dict),
                json.dumps(units_dict),
                json.dumps(m.get("constants", {})),
                json.dumps(m.get("assumptions", [])),
                json.dumps(m.get("boundary_conditions", [])),
                json.dumps(m.get("required_context", {})),
                "analytical_physics",
                0.98,
                m.get("review_status", "APPROVED"),
                now,
                "student2_curated_snapshot",
                "student2_review",
                now,
            ),
        )
        counts["models_added"] += 1

    for ev in evidences:
        evid = ev["evidence_id"]
        if cur.execute("SELECT 1 FROM evidence_records WHERE id=?", (evid,)).fetchone():
            continue
        src = sources.get(ev.get("source_id", ""), {})
        cur.execute(
            """
            INSERT INTO evidence_records
            (id, source_title, original_url, section, supporting_passage, evidence_category,
             validation_status, validation_notes, created_at, extraction_provider, human_review_status, is_heuristic_generated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                evid,
                src.get("title", ev.get("source_id", "Reviewed Source")),
                src.get("url"),
                ev.get("locator", ""),
                ev.get("paraphrase") or ev.get("excerpt") or ev.get("rationale", ""),
                src.get("source_type", "scientific_literature"),
                ev.get("validation_status", "VERIFIED"),
                ev.get("rationale", ""),
                now,
                "student2_curated_snapshot",
                "APPROVED",
                0,
            ),
        )
        counts["evidence_added"] += 1

    conn.commit()
    conn.close()
    return counts


if __name__ == "__main__":
    print(json.dumps(seed_snapshot(), indent=2))
