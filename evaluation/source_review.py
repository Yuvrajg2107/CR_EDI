"""Source, evidence, review, and KG snapshot audit utilities."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional, Sequence

from evaluation.schemas import (
    EvidenceRecord,
    ReviewRecord,
    SourceRecord,
    validate_evidence_links,
    validate_layer,
    validate_review_state,
    validate_source_dedup,
    validate_unique_ids,
)


def load_kg_snapshot(path: str | Path) -> dict[str, Any]:
    """Load a reviewed KG snapshot JSON file."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"KG snapshot at '{file_path}' must be a JSON object.")
    return data


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Load a JSONL file into a list of dictionaries, skipping blank lines."""
    file_path = Path(path)
    records: list[dict[str, Any]] = []
    with file_path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Malformed JSON at {file_path}:{line_no}: {exc}"
                ) from exc
            if not isinstance(obj, dict):
                raise ValueError(
                    f"Expected JSON object at {file_path}:{line_no}, got {type(obj).__name__}."
                )
            records.append(obj)
    return records


def _get_field(obj: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(obj, dict):
            if name in obj and obj[name] is not None:
                return obj[name]
        else:
            val = getattr(obj, name, None)
            if val is not None:
                return val
    return default


def audit_kg_snapshot(
    snapshot: dict[str, Any],
    sources: Sequence[SourceRecord | dict[str, Any]],
    evidence: Sequence[EvidenceRecord | dict[str, Any]],
    reviews: Sequence[ReviewRecord | dict[str, Any]],
    *,
    approved_only: bool = False,
) -> dict[str, Any]:
    """Audit a reviewed KG snapshot against sources, evidence, and reviews.

    Checks:
    - Unique identifiers across sources, evidence, reviews, nodes, edges/claims, models
    - Source deduplication (content_sha256) and patent_family_id grouping
    - Referential integrity (evidence->source, edge/claim->nodes/evidence/model, review->claim/evidence)
    - Orphan models, orphan evidence, orphan sources, and isolated nodes
    - Missing units on quantitative claims/edges/evidence and missing evidence links
    - Duplicate edges by (source, target, relation)
    - Layer / review_state validity and evidence-link governance (T03-T10)
    """
    errors: list[str] = []
    warnings: list[str] = []

    nodes: list[dict[str, Any]] = list(snapshot.get("nodes") or snapshot.get("entities") or [])
    edges: list[dict[str, Any]] = list(
        snapshot.get("edges") or snapshot.get("claims") or snapshot.get("relations") or []
    )
    models: list[dict[str, Any]] = list(snapshot.get("models") or [])

    # 1. Validate Pydantic models & unique IDs
    errors.extend(validate_unique_ids(sources, "source_id", raise_on_error=False))
    errors.extend(validate_unique_ids(evidence, "evidence_id", raise_on_error=False))
    errors.extend(validate_unique_ids(reviews, "review_id", raise_on_error=False))

    if nodes:
        node_id_key = "node_id" if "node_id" in nodes[0] else ("entity_id" if "entity_id" in nodes[0] else "id")
        errors.extend(validate_unique_ids(nodes, node_id_key, raise_on_error=False))
    if edges:
        edge_id_key = "edge_id" if "edge_id" in edges[0] else ("claim_id" if "claim_id" in edges[0] else "id")
        errors.extend(validate_unique_ids(edges, edge_id_key, raise_on_error=False))
    if models:
        model_id_key = "model_id" if "model_id" in models[0] else "id"
        errors.extend(validate_unique_ids(models, model_id_key, raise_on_error=False))

    # Build lookup maps
    sources_map: dict[str, Any] = {
        str(_get_field(s, "source_id")): s for s in sources if _get_field(s, "source_id")
    }
    evidence_map: dict[str, Any] = {
        str(_get_field(e, "evidence_id")): e for e in evidence if _get_field(e, "evidence_id")
    }
    node_ids: set[str] = {
        str(_get_field(n, "node_id", "entity_id", "id"))
        for n in nodes
        if _get_field(n, "node_id", "entity_id", "id") is not None
    }
    model_ids: set[str] = {
        str(_get_field(m, "model_id", "id"))
        for m in models
        if _get_field(m, "model_id", "id") is not None
    }
    edge_ids: set[str] = {
        str(_get_field(e, "edge_id", "claim_id", "id"))
        for e in edges
        if _get_field(e, "edge_id", "claim_id", "id") is not None
    }

    # 2. Source deduplication
    dedup_report = validate_source_dedup(sources)
    errors.extend(dedup_report["errors"])

    # 3. Layer and review_state checks on snapshot & edges
    snapshot_layer = snapshot.get("layer")
    if snapshot_layer is not None:
        try:
            validate_layer(str(snapshot_layer))
        except ValueError as exc:
            errors.append(str(exc))

    # 4. Edge-level checks: node integrity, duplicate edges, missing units, model refs
    seen_edge_triples: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    referenced_models: set[str] = set()
    referenced_evidence: set[str] = set()
    referenced_nodes: set[str] = set()
    missing_units_ids: list[str] = []
    missing_evidence_ids: list[str] = []

    for idx, edge in enumerate(edges):
        eid = str(_get_field(edge, "edge_id", "claim_id", "id", default=f"edge_{idx}"))
        src_node = _get_field(edge, "source_node", "from_id", "source_id", "head")
        tgt_node = _get_field(edge, "target_node", "to_id", "target_id", "tail")
        rel = str(_get_field(edge, "relation", "edge_type", "relation_type", default=""))

        if src_node is not None:
            src_str = str(src_node)
            referenced_nodes.add(src_str)
            if node_ids and src_str not in node_ids:
                errors.append(f"Edge '{eid}' references missing source node '{src_str}'.")
        if tgt_node is not None:
            tgt_str = str(tgt_node)
            referenced_nodes.add(tgt_str)
            if node_ids and tgt_str not in node_ids:
                errors.append(f"Edge '{eid}' references missing target node '{tgt_str}'.")

        if src_node is not None and tgt_node is not None:
            seen_edge_triples[(str(src_node), str(tgt_node), rel)].append(eid)

        edge_layer = _get_field(edge, "layer")
        if edge_layer is not None:
            try:
                validate_layer(str(edge_layer))
            except ValueError as exc:
                errors.append(f"Edge '{eid}': {exc}")

        edge_state = _get_field(edge, "review_state", "status")
        if edge_state is not None:
            try:
                validate_review_state(str(edge_state))
            except ValueError as exc:
                errors.append(f"Edge '{eid}': {exc}")

        model_ref = _get_field(edge, "model_id")
        if model_ref is not None:
            m_str = str(model_ref)
            referenced_models.add(m_str)
            if model_ids and m_str not in model_ids:
                errors.append(f"Edge '{eid}' references missing model '{m_str}'.")

        ev_list = list(_get_field(edge, "evidence_ids", default=[]) or [])
        single_ev = _get_field(edge, "evidence_id")
        if single_ev and single_ev not in ev_list:
            ev_list.append(single_ev)
        if not ev_list:
            missing_evidence_ids.append(eid)
        for ev_id in ev_list:
            referenced_evidence.add(str(ev_id))

        is_quant = bool(
            _get_field(edge, "is_quantitative", False)
            or _get_field(edge, "value", "expected_value", "coefficient") is not None
            or model_ref is not None
        )
        if is_quant and not _get_field(edge, "units", "unit"):
            missing_units_ids.append(eid)
            warnings.append(f"Quantitative edge/claim '{eid}' is missing units.")

    duplicate_edges = {
        f"{k[0]}->{k[1]}[{k[2]}]": ids
        for k, ids in seen_edge_triples.items()
        if len(ids) > 1
    }
    for triple_key, dup_ids in sorted(duplicate_edges.items()):
        errors.append(f"Duplicate edge triple '{triple_key}' across IDs {dup_ids}.")

    # 5. Evidence-link governance (T03, T07-T10)
    link_report = validate_evidence_links(
        edges,
        evidence_map,
        sources_map,
        reviews=reviews,
        approved_export=approved_only,
        raise_on_error=False,
    )
    errors.extend(link_report["errors"])
    warnings.extend(link_report["warnings"])

    # 6. Review referential integrity
    for idx, rev in enumerate(reviews):
        rid = str(_get_field(rev, "review_id", default=f"review_{idx}"))
        cid = _get_field(rev, "claim_id", "target_id")
        if cid is not None and edge_ids and str(cid) not in edge_ids:
            warnings.append(f"Review '{rid}' references unknown claim/edge '{cid}'.")
        for ev_id in _get_field(rev, "evidence_ids", default=[]) or []:
            referenced_evidence.add(str(ev_id))
            if str(ev_id) not in evidence_map:
                errors.append(f"Review '{rid}' references missing evidence_id '{ev_id}'.")

    # 7. Orphan detection
    orphan_models = sorted(model_ids - referenced_models)
    orphan_evidence = sorted(set(evidence_map.keys()) - referenced_evidence)
    used_sources = {
        str(_get_field(ev, "source_id"))
        for ev in evidence_map.values()
        if _get_field(ev, "source_id") is not None
    }
    orphan_sources = sorted(set(sources_map.keys()) - used_sources)
    isolated_nodes = sorted(node_ids - referenced_nodes)

    if orphan_models:
        warnings.append(f"Found {len(orphan_models)} orphan model(s): {orphan_models}.")

    summary = {
        "valid": len(errors) == 0,
        "counts": {
            "nodes": len(nodes),
            "edges": len(edges),
            "models": len(models),
            "sources": len(sources),
            "evidence": len(evidence),
            "reviews": len(reviews),
            "errors": len(errors),
            "warnings": len(warnings),
            "orphan_models": len(orphan_models),
            "orphan_evidence": len(orphan_evidence),
            "orphan_sources": len(orphan_sources),
            "isolated_nodes": len(isolated_nodes),
            "missing_units": len(missing_units_ids),
            "missing_evidence": len(missing_evidence_ids),
            "duplicate_edges": len(duplicate_edges),
            "duplicate_source_sha256": len(dedup_report["duplicate_sha256"]),
            "unresolved_conflicts": len(link_report["unresolved_conflicts"]),
        },
        "errors": errors,
        "warnings": warnings,
        "orphan_models": orphan_models,
        "orphan_evidence": orphan_evidence,
        "orphan_sources": orphan_sources,
        "isolated_nodes": isolated_nodes,
        "missing_units_ids": missing_units_ids,
        "missing_evidence_ids": missing_evidence_ids,
        "duplicate_edges": duplicate_edges,
        "duplicate_source_sha256": dedup_report["duplicate_sha256"],
        "patent_family_groups": dedup_report["patent_family_groups"],
        "unresolved_conflicts": link_report["unresolved_conflicts"],
    }
    return summary


def export_audit_summary_json(
    audit_result: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Write the audit summary dictionary to a formatted JSON file."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        json.dump(audit_result, fh, indent=2, sort_keys=True)
    return out


def export_audit_summary_csv(
    audit_result: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Write flat audit counts and status metrics to a CSV file."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    counts = audit_result.get("counts", {})
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric", "value"])
        writer.writerow(["valid", audit_result.get("valid", False)])
        for key, val in sorted(counts.items()):
            writer.writerow([key, val])
    return out


def run_source_review_audit(
    snapshot_path: str | Path,
    sources_path: str | Path,
    evidence_path: str | Path,
    reviews_path: str | Path,
    *,
    json_out: Optional[str | Path] = None,
    csv_out: Optional[str | Path] = None,
    approved_only: bool = False,
) -> dict[str, Any]:
    """Load KG snapshot + JSONL provenance files, run audit, and optionally export."""
    snapshot = load_kg_snapshot(snapshot_path)
    sources = load_jsonl(sources_path)
    evidence = load_jsonl(evidence_path)
    reviews = load_jsonl(reviews_path)

    summary = audit_kg_snapshot(
        snapshot,
        sources,
        evidence,
        reviews,
        approved_only=approved_only,
    )

    if json_out is not None:
        export_audit_summary_json(summary, json_out)
    if csv_out is not None:
        export_audit_summary_csv(summary, csv_out)
    return summary
