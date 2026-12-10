"""Retrieve approved knowledge and trace causal dependencies for an innovation."""

from collections import defaultdict, deque
from heapq import nsmallest
import json
import re
from typing import Literal
import unicodedata
from uuid import uuid4

from pydantic import BaseModel, Field, FiniteFloat, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.database import EvidenceRecordModel, ExtractedEntityModel, ExtractedPropertyModel, MathematicalModelModel
from app.reasoning.contracts import QuantityValue, ReasoningPath, ReasoningResult, ReasoningStep, UnresolvedItem
from app.reasoning.errors import EpistemicStatus, ReasoningError, ReasoningStatusCode
from app.reasoning.model_registry import model_registry
from app.reasoning.ranking import rank_paths
from app.reasoning.repository_adapter import load_db_snapshot, scientific_entity_criteria
from app.reasoning.semantics import get_predicate_semantics
from app.reasoning.solver import evaluate_model_spec, solve_for_unknown
from app.validation.automatic_knowledge import ACCEPTED_EVIDENCE_STATES
from app.validation.evidence_validator import is_reviewable_source_evidence


class InnovationQuantity(QuantityValue):
    value: FiniteFloat


class InnovationGoal(InnovationQuantity):
    operator: Literal[">=", "<=", "="] = "="


class InnovationScenario(BaseModel):
    model_id: str = Field(min_length=1, max_length=36)
    input_symbol: str = Field(min_length=1, max_length=64)
    baseline: dict[str, InnovationQuantity] = Field(max_length=30)
    change: InnovationQuantity | None = None
    goal: InnovationGoal | None = None


class InnovationAnalysisRequest(BaseModel):
    description: str = Field(min_length=3, max_length=2000)
    direction: Literal["forward", "backward", "both"] = "forward"
    entity_id: str | None = Field(default=None, min_length=1, max_length=36)
    max_hops: int = Field(default=4, ge=1, le=8)
    research_if_missing: bool = False
    include_research_details: bool = False
    scenario: InnovationScenario | None = None

    @field_validator("description", mode="before")
    @classmethod
    def strip_description(cls, value):
        return value.strip() if isinstance(value, str) else value


_QUERY_TERM_EXPANSIONS = {
    "sic": ("silicon", "carbide"),
    "gan": ("gallium", "nitride"),
    "ingan": ("indium", "gallium", "nitride"),
    "ev": ("electric", "vehicle"),
    "led": ("light", "emitting", "diode"),
    "ftw": ("floating", "treatment", "wetland"),
    "ftws": ("floating", "treatment", "wetland"),
    "hrt": ("hydraulic", "residence", "time"),
    "do": ("dissolved", "oxygen"),
    "tn": ("total", "nitrogen"),
    "tp": ("total", "phosphorus"),
    "cod": ("chemical", "oxygen", "demand"),
    "bod": ("biochemical", "oxygen", "demand"),
    "tss": ("total", "suspended", "solids"),
    "bmp": ("best", "management", "practice"),
    "no3": ("nitrate",),
}
_PLURAL_NORMALIZATION = {
    "mosfets": "mosfet",
    "igbts": "igbt",
    "hemts": "hemt",
    "inverters": "inverter",
    "converters": "converter",
    "controllers": "controller",
    "subsystems": "subsystem",
    "components": "component",
    "devices": "device",
    "materials": "material",
    "losses": "loss",
    "systems": "system",
    "leds": "led",
    "chips": "chip",
    "wafers": "wafer",
    "coolers": "cooler",
    "harvesters": "harvester",
    "wetlands": "wetland",
    "ponds": "pond",
    "roots": "root",
    "areas": "area",
    "times": "time",
    "nitrates": "nitrate",
    "nutrients": "nutrient",
    "weirs": "weir",
    "spillways": "spillway",
    "reservoirs": "reservoir",
    "depths": "depth",
    "heights": "height",
    "lengths": "length",
    "ratios": "ratio",
    "coefficients": "coefficient",
    "velocities": "velocity",
    "rates": "rate",
    "efficiencies": "efficiency",
    "macrophytes": "macrophyte",
    "biofilms": "biofilm",
    "nanobubbles": "nanobubble",
    "sediments": "sediment",
    "turbines": "turbine",
    "membranes": "membrane",
    "filters": "filter",
    "plants": "plant",
    "substrates": "substrate",
    "mats": "mat",
    "pollutants": "pollutant",
    "concentrations": "concentration",
    "loads": "load",
    "constraints": "constraint",
    "limits": "limit",
    "pressures": "pressure",
}
_SCOPE_FILLERS = {"a", "an", "the", "any", "some", "this", "that", "existing", "new", "proposed", "modified"}
MAX_TRACE_PATHS = 20


def _words(value: str) -> tuple[str, ...]:
    text = unicodedata.normalize("NFKC", value).casefold()
    text = re.sub(r"\bno\s*3\s*[-–]?\s*n\b", "no3 n", text)
    text = re.sub(r"\bno\s*3\b", "no3", text)
    text = re.sub(r"\bnh\s*4\b", "nh4", text)
    return tuple(re.findall(r"[^\W_]+", text))


def _research_topic(description: str) -> str:
    # Keep later sentences and operating terms. The source registry compacts the query.
    return " ".join(description.split())[:500]


def _canonical_word_variants(words: tuple[str, ...]) -> list[tuple[str, ...]]:
    base = tuple(_PLURAL_NORMALIZATION.get(w, w) for w in words)
    variants = [words]
    if base != words:
        variants.append(base)
    expanded: list[str] = []
    changed = False
    for w in base:
        if w in _QUERY_TERM_EXPANSIONS:
            expanded.extend(_QUERY_TERM_EXPANSIONS[w])
            changed = True
        else:
            expanded.append(w)
    if changed:
        variants.append(tuple(expanded))
    for seed_text in list(dict.fromkeys([" ".join(base), *([" ".join(expanded)] if changed else [])])):
        rev = seed_text
        for abbr, full in _QUERY_TERM_EXPANSIONS.items():
            if len(full) >= 2:
                rev = re.sub(rf"\b{' '.join(full)}\b", abbr, rev)
        if rev != seed_text:
            variants.append(tuple(rev.split()))
        if "hydraulic retention time" in seed_text:
            variants.append(tuple(seed_text.replace("hydraulic retention time", "hydraulic residence time").split()))
        if "hydraulic residence time" in seed_text:
            variants.append(tuple(seed_text.replace("hydraulic residence time", "hydraulic retention time").split()))
        if "no3 n" in seed_text:
            variants.append(tuple(seed_text.replace("no3 n", "nitrate").split()))
        elif "no3" in seed_text:
            variants.append(tuple(re.sub(r"\bno3\b", "nitrate", seed_text).split()))
        if "nitrate" in seed_text:
            variants.append(tuple(re.sub(r"\bnitrate\b", "no3 n", seed_text).split()))
    return list(dict.fromkeys(v for v in variants if v))


def _concept_base_key(name: str) -> tuple[str, ...]:
    """Canonical phrase key for grouping exact-concept aliases (e.g. 'FTW' vs 'Floating Treatment Wetland (FTW) System')."""
    stripped = re.sub(r"\s*\([^)]{1,24}\)\s*", " ", name or "").strip() or (name or "")
    base = tuple(_PLURAL_NORMALIZATION.get(w, w) for w in _words(stripped))
    expanded: list[str] = []
    for w in base:
        if w in _QUERY_TERM_EXPANSIONS:
            expanded.extend(_QUERY_TERM_EXPANSIONS[w])
        else:
            expanded.append(w)
    if len(expanded) >= 3 and expanded[-1] in {"system", "subsystem", "unit", "device"}:
        expanded = expanded[:-1]
    return tuple(expanded)


def _entity_terms(row) -> set[tuple[str, ...]]:
    try:
        aliases = json.loads(row.aliases_json or "[]")
    except ValueError:
        aliases = []
    if not isinstance(aliases, list):
        aliases = []
    candidates = [row.name, row.normalized_name, *aliases]
    stripped = re.sub(r"\s*\([^)]{2,24}\)\s*$", "", row.name or "").strip()
    if stripped and stripped != row.name and len(_words(stripped)) >= 2:
        candidates.append(stripped)
    terms: set[tuple[str, ...]] = set()
    for value in candidates:
        if isinstance(value, str):
            w = _words(value)
            if w:
                terms.update(_canonical_word_variants(w))
    return terms


def _catalog_matches(db: Session, request: InnovationAnalysisRequest):
    entity = ExtractedEntityModel
    query = db.query(entity.id, entity.name, entity.normalized_name, entity.layer, entity.aliases_json).filter(
        *scientific_entity_criteria(),
    )
    selected = query.filter(entity.id == request.entity_id).first() if request.entity_id else None
    desc_variants = _canonical_word_variants(_words(request.description))
    desc_word_sets = [set(v) for v in desc_variants]

    def ranked_matches():
        for row in query.yield_per(250):
            best = (0, 0)
            for term in _entity_terms(row):
                for words, word_set in zip(desc_variants, desc_word_sets):
                    if term == words:
                        score = (3, len(term))
                    elif len(words) >= len(term) and any(
                        words[i:i + len(term)] == term for i in range(len(words) - len(term) + 1)
                    ):
                        score = (2, len(term))
                    else:
                        shared = len(set(term) & word_set)
                        score = (1, shared) if shared >= 2 and shared >= len(set(term)) / 2 else (0, 0)
                    best = max(best, score)
            if best[0]:
                yield best, row

    ranked = nsmallest(20, ranked_matches(), key=lambda x: (-x[0][0], -x[0][1], x[1].name.casefold(), x[1].id))
    if not request.entity_id and ranked:
        if len(ranked) == 1 or ranked[0][0] > ranked[1][0]:
            selected = ranked[0][1]
        else:
            top_score = ranked[0][0]
            tied = [row for score, row in ranked if score == top_score]
            distinct_names = {row.normalized_name.casefold() for row in tied}
            if len(distinct_names) > 1 and top_score[0] >= 2:
                # Multiple distinct named concepts appeared in one query: prefer the one with approved graph connectivity.
                snap = load_db_snapshot(db, scientific_only=True)
                deg = defaultdict(int)
                for edge in snap.edges:
                    if not edge.has_conflict and edge.evidence_ids and edge.explanation.strip():
                        deg[edge.source_id] += 1
                        deg[edge.target_id] += 1
                selected = max(
                    tied,
                    key=lambda r: (
                        1 if deg.get(r.id, 0) > 0 else 0,
                        1 if r.layer == "Layer 1: Product" else 0,
                        deg.get(r.id, 0),
                        -len(r.name),
                        r.name.casefold(),
                    ),
                )
    return ranked, selected


def _trace(
    snapshot,
    entity_id: str,
    direction: str,
    max_hops: int,
    *,
    equivalent_ids: list[str] | None = None,
    secondary_ids: list[str] | None = None,
) -> ReasoningResult:
    adjacency = defaultdict(list)
    skipped = defaultdict(set)
    for edge in sorted(snapshot.edges, key=lambda item: item.id):
        semantics = get_predicate_semantics(edge.predicate)
        traversal = semantics.forward_direction if direction == "forward" else semantics.backward_direction
        if traversal == "none":
            continue
        start, end = (edge.source_id, edge.target_id) if traversal == "source_to_target" else (edge.target_id, edge.source_id)
        if edge.has_conflict or not edge.evidence_ids or not edge.explanation.strip():
            skipped[start].add("conflict" if edge.has_conflict else "evidence")
            continue
        adjacency[start].append(ReasoningStep(
            relationship_id=edge.id,
            from_entity_id=start,
            from_entity_name=snapshot.entities_by_id[start]["name"],
            to_entity_id=end,
            to_entity_name=snapshot.entities_by_id[end]["name"],
            predicate=edge.predicate,
            semantic_category=semantics.category,
            direction=traversal,
            mechanism=edge.explanation,
            evidence_ids=edge.evidence_ids,
            source_references=edge.source_references,
            supporting_passages=edge.supporting_passages,
        ))

    primary_seeds = list(dict.fromkeys([entity_id, *(equivalent_ids or [])]))
    extra_seeds = [sid for sid in (secondary_ids or []) if sid not in primary_seeds]
    reached = set(primary_seeds) | set(extra_seeds)
    seen_chains: set[tuple[tuple[str, ...], tuple[str, ...], str]] = set()

    def _bfs(seeds: list[str], budget: int) -> list[ReasoningPath]:
        collected: list[ReasoningPath] = []
        queue = deque([((sid,), ()) for sid in seeds])
        while queue and len(collected) < budget:
            entities, steps = queue.popleft()
            if len(steps) == max_hops:
                continue
            for step in adjacency[entities[-1]]:
                if step.to_entity_id in entities:
                    continue
                next_steps = steps + (step,)
                next_entities = entities + (step.to_entity_id,)
                reached.add(step.to_entity_id)
                edge_ids = [item.relationship_id for item in next_steps]
                chain_sig = (
                    tuple(snapshot.entities_by_id[eid]["name"].casefold() for eid in next_entities),
                    tuple(item.predicate for item in next_steps),
                    (next_steps[-1].supporting_passages[0] if next_steps[-1].supporting_passages else "").casefold(),
                )
                if chain_sig not in seen_chains:
                    seen_chains.add(chain_sig)
                    collected.append(ReasoningPath(
                        rank=0,
                        path_id=f"{direction}:" + ":".join(edge_ids),
                        epistemic_status=EpistemicStatus.QUALITATIVE_SUPPORTED,
                        entity_ids=list(next_entities),
                        entity_names=[snapshot.entities_by_id[eid]["name"] for eid in next_entities],
                        relationship_ids=edge_ids,
                        steps=list(next_steps),
                    ))
                    if len(collected) == budget:
                        break
                queue.append((next_entities, next_steps))
        return collected

    primary_paths = _bfs(primary_seeds, MAX_TRACE_PATHS)
    remaining = max(0, MAX_TRACE_PATHS - len(primary_paths))
    secondary_paths = _bfs(extra_seeds, remaining) if extra_seeds and remaining else []
    ranked_all = rank_paths(primary_paths) + rank_paths(secondary_paths)
    for idx, p in enumerate(ranked_all, start=1):
        p.rank = idx

    unresolved = []
    for eid in sorted(reached):
        name = snapshot.entities_by_id.get(eid, {}).get("name", "Selected entity")
        if "conflict" in skipped[eid]:
            unresolved.append(UnresolvedItem(entity_id=eid, code=ReasoningStatusCode.CONFLICTING_EVIDENCE,
                reason=f"A dependency linked to {name} has conflicting evidence and needs review."))
        if "evidence" in skipped[eid]:
            unresolved.append(UnresolvedItem(entity_id=eid, code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                reason=f"A dependency linked to {name} lacks an approved source passage or a documented mechanism."))
    if not ranked_all and not unresolved:
        unresolved.append(UnresolvedItem(entity_id=entity_id, code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
            reason="The approved graph has no supported dependency in this direction for the selected entity."))
    status = EpistemicStatus.UNRESOLVED
    if ranked_all:
        status = EpistemicStatus.PARTIALLY_UNRESOLVED if unresolved else EpistemicStatus.QUALITATIVE_SUPPORTED
    return ReasoningResult(
        request_id=str(uuid4()), scenario_id="innovation-analysis", graph_snapshot_id=snapshot.snapshot_id,
        direction=direction, status="completed" if ranked_all else "unresolved", epistemic_status=status,
        paths=ranked_all, unresolved=unresolved,
        search_truncated=len(ranked_all) == MAX_TRACE_PATHS,
        truncation_reason="Path limit reached" if len(ranked_all) == MAX_TRACE_PATHS else None,
        execution_budget={"max_hops": max_hops, "max_paths": MAX_TRACE_PATHS},
    )


def _architecture_links(snapshot, seed_ids: set[str], max_hops: int = 2, extra_urls: set[str] | None = None) -> tuple[list[dict], set[str]]:
    """Collect verified structural, principle, and model-binding edges around seed entities."""
    allowed_categories = {"structural", "principle", "model_binding"}
    links_by_id = {}
    frontier = set(seed_ids)
    visited = set(seed_ids)
    url_set = {u.strip() for u in (extra_urls or set()) if isinstance(u, str) and u.strip()}

    def _add_edge(edge, category):
        links_by_id[edge.id] = {
            "relationship_id": edge.id,
            "source_entity_id": edge.source_id,
            "source_entity_name": snapshot.entities_by_id[edge.source_id]["name"],
            "source_layer": snapshot.entities_by_id[edge.source_id]["layer"],
            "predicate": edge.predicate,
            "semantic_category": category,
            "target_entity_id": edge.target_id,
            "target_entity_name": snapshot.entities_by_id[edge.target_id]["name"],
            "target_layer": snapshot.entities_by_id[edge.target_id]["layer"],
            "mechanism": edge.explanation,
            "evidence_ids": edge.evidence_ids,
            "source_references": edge.source_references,
            "supporting_passages": edge.supporting_passages,
        }

    for _ in range(min(max_hops, 2)):
        next_frontier = set()
        for edge in sorted(snapshot.edges, key=lambda item: item.id):
            if edge.has_conflict or not edge.evidence_ids or not edge.explanation.strip():
                continue
            semantics = get_predicate_semantics(edge.predicate)
            if semantics.category not in allowed_categories:
                continue
            if edge.source_id in frontier or edge.target_id in frontier:
                if edge.id not in links_by_id:
                    _add_edge(edge, semantics.category)
                for nid in (edge.source_id, edge.target_id):
                    if nid not in visited:
                        next_frontier.add(nid)
        visited.update(next_frontier)
        frontier = next_frontier
        if not frontier or len(links_by_id) >= 40:
            break
    if url_set and len(links_by_id) < 40:
        for edge in sorted(snapshot.edges, key=lambda item: item.id):
            if edge.id in links_by_id or edge.has_conflict or not edge.evidence_ids or not edge.explanation.strip():
                continue
            semantics = get_predicate_semantics(edge.predicate)
            if semantics.category not in allowed_categories:
                continue
            if any(ref in url_set for ref in (edge.source_references or [])):
                _add_edge(edge, semantics.category)
                if len(links_by_id) >= 40:
                    break
    links = list(links_by_id.values())[:40]
    reached_ids = set(seed_ids)
    for link in links:
        reached_ids.add(link["source_entity_id"])
        reached_ids.add(link["target_entity_id"])
    return links, reached_ids


def _model_options(db, snapshot, entity_ids):
    if not entity_ids:
        return
    model = MathematicalModelModel
    rows = db.query(model).filter(model.review_status == "APPROVED", model.entity_id.in_(entity_ids)).order_by(
        model.model_name, model.id,
    ).limit(30).all()
    loaded = []
    all_ev_ids = set()
    for row in rows:
        try:
            spec = model_registry.load_from_db(db, row.id, require_reviewed_evidence=True)
        except (ValueError, TypeError, ReasoningError):
            continue
        if not spec or not spec.inputs or spec.model_id != row.id:
            continue
        loaded.append((row, spec))
        all_ev_ids.update(spec.evidence_ids)
    url_by_ev_id = (
        {
            ev_id: url
            for ev_id, url in db.query(EvidenceRecordModel.id, EvidenceRecordModel.original_url).filter(
                EvidenceRecordModel.id.in_(all_ev_ids)
            ).all()
        }
        if all_ev_ids else {}
    )
    for row, spec in loaded:
        yield spec, {
            "id": spec.model_id, "name": spec.model_name, "equation": spec.expression,
            "entity_id": row.entity_id, "entity_name": snapshot.entities_by_id.get(row.entity_id, {}).get("name", row.entity_id),
            "inputs": spec.inputs, "output": spec.output, "assumptions": spec.assumptions,
            "validity_range": row.validity_range, "boundary_conditions": spec.boundary_conditions,
            "source_urls": list(dict.fromkeys(url_by_ev_id.get(eid) for eid in spec.evidence_ids if url_by_ev_id.get(eid))),
        }


def _reference_models(db, snapshot, entity_ids, calculable_ids):
    if not entity_ids:
        return []
    rows = (
        db.query(MathematicalModelModel, EvidenceRecordModel)
        .join(EvidenceRecordModel, EvidenceRecordModel.model_id == MathematicalModelModel.id)
        .filter(
            MathematicalModelModel.review_status == "APPROVED",
            MathematicalModelModel.entity_id.in_(entity_ids),
            EvidenceRecordModel.human_review_status.in_(ACCEPTED_EVIDENCE_STATES),
        )
        .order_by(MathematicalModelModel.model_name, MathematicalModelModel.id, EvidenceRecordModel.id)
        .limit(80)
        .all()
    )
    refs = {}
    for row, evidence in rows:
        if not is_reviewable_source_evidence(evidence):
            continue
        item = refs.get(row.id)
        if item is None:
            try:
                variables = json.loads(row.variables_json or "{}")
            except ValueError:
                variables = {}
            try:
                units = json.loads(row.units_json or "{}")
            except ValueError:
                units = {}
            item = {
                "id": row.id,
                "name": row.model_name,
                "equation": row.equation,
                "entity_id": row.entity_id,
                "entity_name": snapshot.entities_by_id.get(row.entity_id, {}).get("name", row.entity_id),
                "assumptions": row.assumptions,
                "validity_range": row.validity_range,
                "variables": variables if isinstance(variables, dict) else {},
                "units": units if isinstance(units, dict) else {},
                "calculable": row.id in calculable_ids,
                "source_urls": [],
                "source_titles": [],
                "passages": [],
            }
            refs[row.id] = item
        if evidence.original_url and evidence.original_url not in item["source_urls"]:
            item["source_urls"].append(evidence.original_url)
        if evidence.source_title and evidence.source_title not in item["source_titles"]:
            item["source_titles"].append(evidence.source_title)
        if evidence.supporting_passage and evidence.supporting_passage not in item["passages"]:
            item["passages"].append(evidence.supporting_passage)
    return list(refs.values())


def _reported_values(db, snapshot, entity_ids, cited_urls=None):
    filters = []
    if entity_ids:
        filters.append(ExtractedPropertyModel.entity_id.in_(entity_ids))
    if cited_urls:
        filters.append(EvidenceRecordModel.original_url.in_(cited_urls))
    if not filters:
        return []
    rows = (db.query(ExtractedPropertyModel, EvidenceRecordModel)
        .join(EvidenceRecordModel, EvidenceRecordModel.property_id == ExtractedPropertyModel.id)
        .filter(or_(*filters), ExtractedPropertyModel.review_status == "APPROVED",
                EvidenceRecordModel.human_review_status.in_(ACCEPTED_EVIDENCE_STATES))
        .order_by(ExtractedPropertyModel.id, EvidenceRecordModel.id).limit(200).all())
    by_dedup_key = {}
    for prop, evidence in rows:
        if prop.entity_id not in snapshot.entities_by_id or not is_reviewable_source_evidence(evidence):
            continue
        ent_name = snapshot.entities_by_id[prop.entity_id]["name"]
        raw_val = unicodedata.normalize("NFKC", prop.value or "").strip()
        raw_unit = unicodedata.normalize("NFKC", prop.unit or "").strip()
        if raw_unit and raw_val.endswith(raw_unit):
            clean_val = raw_val[:-len(raw_unit)].strip() or raw_val
        elif raw_unit == "%" and raw_val.endswith("%"):
            clean_val = raw_val[:-1].strip() or raw_val
        else:
            clean_val = raw_val
        norm_unit_key = raw_unit.replace("²", "2").replace("³", "3").replace(" ", "").casefold()
        dedup_key = (
            re.sub(r"\s+", "", clean_val).casefold(),
            norm_unit_key,
            (evidence.original_url or evidence.source_title or "").casefold(),
        )
        candidate = {
            "entity_name": ent_name,
            "name": prop.property_name,
            "value": clean_val,
            "unit": raw_unit,
            "source_title": evidence.source_title,
            "source_url": evidence.original_url,
            "passage": evidence.supporting_passage,
        }
        existing = by_dedup_key.get(dedup_key)
        if existing is None:
            by_dedup_key[dedup_key] = candidate
        else:
            # Prefer a specific metric label over generic 'Mass'/'Rate'/'Value'
            generic = {"rate", "mass", "value", "increase", "improvement"}
            existing_score = (0 if (existing["name"] or "").strip().casefold() in generic else 1, len(existing["name"] or ""))
            cand_score = (0 if (candidate["name"] or "").strip().casefold() in generic else 1, len(candidate["name"] or ""))
            if cand_score > existing_score:
                by_dedup_key[dedup_key] = candidate
        if len(by_dedup_key) >= 40:
            break
    return list(by_dedup_key.values())


def _topic_findings(db, snapshot, ranked, reached, cited_urls, analyses, architecture_links, selected_id) -> list[dict]:
    """Return verified entity-level scientific evidence for matched concepts and cited domain papers."""
    ranked_ids = {row.id for _, row in ranked if row.id in snapshot.entities_by_id}
    cand_ids = (set(reached) | ranked_ids) - ({selected_id} if selected_id else set())
    filters = []
    if cand_ids:
        filters.append(EvidenceRecordModel.entity_id.in_(cand_ids))
    if cited_urls:
        filters.append(EvidenceRecordModel.original_url.in_(cited_urls))
    if not filters:
        return []

    seen_passages = {
        " ".join((p or "").split()).casefold()
        for result in analyses.values()
        for path in result.paths
        for step in path.steps
        for p in (step.supporting_passages or [])
    } | {
        " ".join((p or "").split()).casefold()
        for link in architecture_links
        for p in (link.get("supporting_passages") or [])
    }

    rows = (
        db.query(EvidenceRecordModel)
        .filter(
            or_(*filters),
            EvidenceRecordModel.entity_id.is_not(None),
            EvidenceRecordModel.property_id.is_(None),
            EvidenceRecordModel.human_review_status.in_(ACCEPTED_EVIDENCE_STATES),
        )
        .order_by(EvidenceRecordModel.created_at.desc(), EvidenceRecordModel.id)
        .limit(180)
        .all()
    )

    findings = {}
    ranked_order = {row.id: idx for idx, (_, row) in enumerate(ranked)}
    for ev in rows:
        ent = snapshot.entities_by_id.get(ev.entity_id)
        if not ent or not is_reviewable_source_evidence(ev):
            continue
        p_norm = " ".join((ev.supporting_passage or "").split()).casefold()
        if not p_norm or p_norm in seen_passages:
            continue
        if ev.entity_id in findings:
            continue
        findings[ev.entity_id] = {
            "entity_id": ev.entity_id,
            "entity_name": ent["name"],
            "layer": ent["layer"],
            "description": ent.get("description") or "",
            "passage": ev.supporting_passage,
            "source_title": ev.source_title,
            "source_url": ev.original_url,
            "_rank": ranked_order.get(ev.entity_id, 999),
        }
    ordered = sorted(findings.values(), key=lambda item: (item["_rank"], item["entity_name"].casefold()))[:25]
    for item in ordered:
        item.pop("_rank", None)
    return ordered


def _calculate_scenario(scenario, spec):
    variable = next((item for item in spec.inputs if item.symbol == scenario.input_symbol), None)
    if variable is None:
        return {"issue": "Choose a variable from the selected model."}
    baseline = {key: value for key, value in scenario.baseline.items() if key in {item.symbol for item in spec.inputs}}
    comparison = requirement = None
    if scenario.change:
        changed = dict(baseline)
        change = scenario.change
        changed[variable.symbol] = QuantityValue(value=change.value, unit=change.unit)
        comparison = evaluate_model_spec(spec, baseline, changed)
        if (
            comparison
            and comparison.baseline_output
            and comparison.absolute_delta
            and abs(comparison.baseline_output.value) > 1e-12
        ):
            pct = round((comparison.absolute_delta.value / comparison.baseline_output.value) * 100.0, 2)
            comparison = comparison.model_copy(update={"relative_delta_pct": pct}) if hasattr(comparison, "relative_delta_pct") else comparison
    if scenario.goal:
        requirement = solve_for_unknown(spec, scenario.goal.operator,
            QuantityValue(value=scenario.goal.value, unit=scenario.goal.unit),
            {key: value for key, value in baseline.items() if key != variable.symbol}, variable.symbol)
    return {"model_id": spec.model_id, "comparison": comparison, "requirement": requirement}


def _scenario_from_description(description, spec):
    """Recognize explicit model-symbol values. Other prose remains qualitative."""
    number = r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"

    def quantity_pattern(variable):
        unit = "" if variable.unit == "dimensionless" else rf"\s+{re.escape(variable.unit)}"
        return rf"({number}){unit}(?![\w/.^])"

    baseline = {}
    changes = []
    for variable in spec.inputs:
        names = [re.escape(variable.symbol)]
        if variable.description and len(variable.description.strip()) >= 3:
            names.append(re.escape(variable.description.strip()))
        symbol = rf"(?<![\w.])(?:{'|'.join(names)})\b"
        quantity = quantity_pattern(variable)
        match = re.search(rf"{symbol}\s+from\s+{quantity}\s+to\s+{quantity}", description, re.I)
        if match:
            baseline[variable.symbol] = QuantityValue(value=float(match[1]), unit=variable.unit)
            changes.append((variable.symbol, QuantityValue(value=float(match[2]), unit=variable.unit)))
        elif pct_match := re.search(rf"(increase|decrease)\s+{symbol}\s+from\s+{quantity}\s+by\s+({number})\s*%", description, re.I):
            base_val = float(pct_match[2])
            pct_val = float(pct_match[3]) * (1.0 if pct_match[1].lower() == "increase" else -1.0)
            baseline[variable.symbol] = QuantityValue(value=base_val, unit=variable.unit)
            changes.append((variable.symbol, QuantityValue(value=base_val * (1.0 + pct_val / 100.0), unit=variable.unit)))
        elif match := re.search(rf"{symbol}\s*=\s*{quantity}", description, re.I):
            baseline[variable.symbol] = QuantityValue(value=float(match[1]), unit=variable.unit)
    if len(changes) > 1:
        return None
    goal_match = re.search(rf"\btarget\s+{re.escape(spec.output.symbol)}\s*(>=|<=|=)\s*{quantity_pattern(spec.output)}", description)
    goal = {"operator": goal_match[1], "value": float(goal_match[2]), "unit": spec.output.unit} if goal_match else None
    if not changes and (not goal or len(spec.inputs) != 1):
        return None
    symbol, change = changes[0] if changes else (spec.inputs[0].symbol, None)
    try:
        return InnovationScenario(model_id=spec.model_id, input_symbol=symbol,
                                  baseline={k: v.model_dump() for k, v in baseline.items()},
                                  change=change.model_dump() if change else None, goal=goal)
    except ValueError:
        return None


def _related_products(snapshot, seed_ids, forward, max_hops):
    if isinstance(seed_ids, str):
        seed_set = {seed_ids}
    else:
        seed_set = set(seed_ids)
    products = {eid: "Downstream dependency" for path in forward.paths for eid in path.entity_ids[1:]
                if snapshot.entities_by_id[eid]["layer"] == "Layer 1: Product" and eid not in seed_set}
    parents = defaultdict(set)
    for edge in snapshot.edges:
        if edge.has_conflict or not edge.evidence_ids or not edge.explanation.strip():
            continue
        if edge.predicate in {"contains", "consists_of", "made_of", "fabricated_from"}:
            parents[edge.target_id].add(edge.source_id)
        elif edge.predicate == "part_of":
            parents[edge.source_id].add(edge.target_id)
    frontier, seen = set(seed_set), set(seed_set)
    for _ in range(max_hops):
        frontier = {parent for child in frontier for parent in parents[child]} - seen
        if not frontier:
            break
        seen.update(frontier)
        for eid in frontier:
            if snapshot.entities_by_id[eid]["layer"] == "Layer 1: Product":
                products.setdefault(eid, "Contains or uses the component or material")
    return [{"entity_id": eid, "name": snapshot.entities_by_id[eid]["name"], "connection": products[eid]}
            for eid in sorted(products, key=lambda eid: (snapshot.entities_by_id[eid]["name"], eid))[:20]]


def _build_subgraph(snapshot, selected_id, analyses, products, matches, architecture_links=None, extra_node_ids=None):
    node_ids = {selected_id} if selected_id else set()
    if extra_node_ids:
        node_ids.update(nid for nid in extra_node_ids if nid in snapshot.entities_by_id)
    role_by_id = {}
    if selected_id:
        role_by_id[selected_id] = "selected"
    edge_map = {}
    for direction, result in analyses.items():
        for path in result.paths:
            for eid in path.entity_ids:
                node_ids.add(eid)
                if eid != selected_id:
                    role_by_id.setdefault(eid, "downstream" if direction == "forward" else "upstream")
            for step in path.steps:
                edge_map.setdefault(step.relationship_id, {
                    "id": step.relationship_id,
                    "from": step.from_entity_id,
                    "to": step.to_entity_id,
                    "label": step.predicate,
                    "mechanism": step.mechanism,
                    "direction": direction,
                    "source_references": step.source_references,
                })
    for link in architecture_links or []:
        node_ids.add(link["source_entity_id"])
        node_ids.add(link["target_entity_id"])
        if link["source_entity_id"] != selected_id:
            role_by_id.setdefault(link["source_entity_id"], "architecture")
        if link["target_entity_id"] != selected_id:
            role_by_id.setdefault(link["target_entity_id"], "architecture")
        edge_map.setdefault(link["relationship_id"], {
            "id": link["relationship_id"],
            "from": link["source_entity_id"],
            "to": link["target_entity_id"],
            "label": link["predicate"],
            "mechanism": link["mechanism"],
            "direction": link["semantic_category"],
            "source_references": link["source_references"],
        })
    for product in products:
        eid = product["entity_id"]
        node_ids.add(eid)
        role_by_id.setdefault(eid, "product")
    for match in matches[:12]:
        eid = match["entity_id"]
        if eid in snapshot.entities_by_id:
            node_ids.add(eid)
            role_by_id.setdefault(eid, "matched")
    for edge in snapshot.edges:
        if edge.has_conflict or not edge.evidence_ids or not edge.explanation.strip():
            continue
        if edge.source_id in node_ids and edge.target_id in node_ids:
            sem = get_predicate_semantics(edge.predicate)
            edge_map.setdefault(edge.id, {
                "id": edge.id,
                "from": edge.source_id,
                "to": edge.target_id,
                "label": edge.predicate,
                "mechanism": edge.explanation,
                "direction": sem.category if sem.category in {"structural", "principle", "model_binding"} else "structural",
                "source_references": edge.source_references,
            })
    nodes = []
    for nid in sorted(node_ids):
        ent = snapshot.entities_by_id.get(nid)
        if not ent:
            continue
        nodes.append({
            "id": nid,
            "label": ent["name"],
            "layer": ent["layer"],
            "role": role_by_id.get(nid, "context"),
        })
    return {"nodes": nodes, "edges": list(edge_map.values())}


def _related_documents(db, analyses, architecture_links, reported_values, reference_models, topic_findings=None) -> list[dict]:
    ev_ids = set()
    for result in analyses.values():
        for path in result.paths:
            for step in path.steps:
                ev_ids.update(step.evidence_ids or [])
    for link in architecture_links:
        ev_ids.update(link.get("evidence_ids") or [])

    docs_by_key: dict[tuple[str, str], dict] = {}

    def _add(title: str | None, url: str | None):
        clean_url = (url or "").strip()
        clean_title = " ".join((title or "").split()).strip()
        if not clean_url and not clean_title:
            return
        key = (clean_url.casefold(), clean_title.casefold())
        if key not in docs_by_key:
            docs_by_key[key] = {
                "title": clean_title or clean_url,
                "url": clean_url or None,
                "evidence_count": 0,
            }
        docs_by_key[key]["evidence_count"] += 1

    if ev_ids:
        for title, url in db.query(EvidenceRecordModel.source_title, EvidenceRecordModel.original_url).filter(
            EvidenceRecordModel.id.in_(ev_ids)
        ).all():
            _add(title, url)
    for item in reported_values:
        _add(item.get("source_title"), item.get("source_url"))
    for item in (topic_findings or []):
        _add(item.get("source_title"), item.get("source_url"))
    for mod in reference_models:
        titles = mod.get("source_titles") or []
        urls = mod.get("source_urls") or []
        for idx in range(max(len(titles), len(urls))):
            _add(titles[idx] if idx < len(titles) else (titles[0] if titles else mod.get("name")),
                 urls[idx] if idx < len(urls) else (urls[0] if urls else None))
    return sorted(docs_by_key.values(), key=lambda d: (-d["evidence_count"], d["title"].casefold()))[:25]


def _normalize_scope_tokens(words: tuple[str, ...]) -> tuple[str, ...]:
    normalized = []
    for w in words:
        w = _PLURAL_NORMALIZATION.get(w, w)
        if w.endswith("ies") and len(w) > 5:
            w = w[:-3] + "y"
        elif w.endswith("s") and len(w) > 4 and not w.endswith(("ss", "us", "is", "as")):
            w = w[:-1]
        normalized.append(w)
    return tuple(normalized)


def _analyze_summary(
    selected,
    snapshot,
    analyses,
    products,
    models,
    reported_values,
    subgraph,
    architecture_links=None,
    reference_models=None,
    related_documents=None,
    topic_findings=None,
):
    forward_count = len(analyses.get("forward").paths) if "forward" in analyses else 0
    backward_count = len(analyses.get("backward").paths) if "backward" in analyses else 0
    arch_count = len(architecture_links or [])
    ref_models_count = len(reference_models or [])
    docs_count = len(related_documents or [])
    findings_count = len(topic_findings or [])
    layers_covered = defaultdict(list)
    for node in subgraph.get("nodes", []):
        if node["label"] not in layers_covered[node["layer"]]:
            layers_covered[node["layer"]].append(node["label"])
    model_summary_count = len(models) if models else ref_models_count
    model_label = "mathematical model(s)" if models else ("extracted equation(s)" if ref_models_count else "mathematical model(s)")
    if forward_count or backward_count or arch_count:
        headline = (
            f"For {selected.name}, traced {forward_count} downstream impact path(s), "
            f"{backward_count} upstream requirement path(s), {len(products)} related product(s), "
            f"and {model_summary_count} {model_label} from the evidence-backed graph."
        )
    else:
        headline = (
            f"Matched {selected.name} ({selected.layer}), but the approved knowledge graph does not yet have "
            f"verified forward or backward causal paths for it."
        )
    return {
        "headline": headline,
        "matched_layer": selected.layer,
        "downstream_count": forward_count,
        "upstream_count": backward_count,
        "related_products_count": len(products),
        "models_count": len(models),
        "reference_models_count": ref_models_count,
        "architecture_links_count": arch_count,
        "reported_values_count": len(reported_values),
        "topic_findings_count": findings_count,
        "related_documents_count": docs_count,
        "layers_covered": dict(sorted(layers_covered.items())),
    }


def analyze_innovation(db: Session, request: InnovationAnalysisRequest) -> dict:
    ranked, selected = _catalog_matches(db, request)
    matches = [{"entity_id": row.id, "name": row.name, "layer": row.layer} for _, row in ranked]
    analysis = None
    analyses = {}
    models = []
    reference_models = []
    products = []
    reported_values = []
    architecture_links = []
    topic_findings = []
    related_documents = []
    quantitative = None
    applied_scenario = request.scenario
    research_query = None
    application_supported = None
    selected_entity = None
    subgraph = {"nodes": [], "edges": []}
    summary = None
    if selected:
        selected_row = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == selected.id).first()
        selected_entity = {
            "id": selected.id,
            "name": selected.name,
            "layer": selected.layer,
            "description": selected_row.description if selected_row else None,
        }
        if not any(item["entity_id"] == selected.id for item in matches):
            matches.insert(0, {"entity_id": selected.id, "name": selected.name, "layer": selected.layer})
        snapshot = load_db_snapshot(db, scientific_only=True)
        selected_base = _concept_base_key(selected.name)
        equivalent_ids = sorted(
            [
                eid
                for eid, ent in snapshot.entities_by_id.items()
                if eid != selected.id
                and _concept_base_key(ent["name"]) == selected_base
                and (not request.entity_id or ent["layer"] == selected.layer)
            ],
            key=lambda eid: (snapshot.entities_by_id[eid]["name"], eid),
        )
        seed_ids = [selected.id, *equivalent_ids]
        selected_abbrs = {tok.casefold() for tok in re.findall(r"\(([A-Za-z][A-Za-z0-9-]{1,12})\)", selected.name or "")}
        secondary_ids = [
            row.id
            for score, row in ranked
            if row.id not in seed_ids
            and row.id in snapshot.entities_by_id
            and (
                score[0] >= 2
                or (
                    score[0] == 1
                    and score[1] >= 2
                    and selected_abbrs
                    and bool(selected_abbrs & set(_words(row.name)))
                )
            )
        ]
        directions = ("forward", "backward") if request.direction == "both" else (request.direction,)
        analyses = {
            direction: _trace(
                snapshot,
                selected.id,
                direction,
                request.max_hops,
                equivalent_ids=equivalent_ids,
                secondary_ids=secondary_ids,
            )
            for direction in directions
        }
        analysis = analyses[directions[0]]
        initial_urls = {
            ref for result in analyses.values() for path in result.paths
            for step in path.steps for ref in (step.source_references or [])
            if isinstance(ref, str) and ref.startswith(("http://", "https://"))
        }
        architecture_links, structural_reached = _architecture_links(
            snapshot,
            set(seed_ids) | set(secondary_ids),
            max_hops=2,
            extra_urls=initial_urls,
        )
        gaps = [{"message": item.reason, "code": item.code, "direction": direction}
                for direction, result in analyses.items() for item in result.unresolved]
        if all(not result.paths for result in analyses.values()):
            topic = re.split(r"[.!?]\s", request.description, maxsplit=1)[0].strip(" .!?")
            base_name = re.sub(r"\s*\([^)]{2,24}\)\s*$", "", selected.name).strip()
            topic_variants = _canonical_word_variants(_words(topic))
            selected_in_topic = (
                _words(selected.name) == _words(topic)
                or selected.name.casefold() in topic.casefold()
                or (base_name and base_name.casefold() in topic.casefold())
                or any(
                    len(tv) >= len(sv) and any(tv[i:i + len(sv)] == sv for i in range(len(tv) - len(sv) + 1))
                    for sv in _canonical_word_variants(_words(selected.name))
                    for tv in topic_variants
                )
            )
            research_query = topic[:500] if selected_in_topic else f"{selected.name} {topic}"[:500]
        if request.direction == "both":
            products = _related_products(snapshot, seed_ids, analyses["forward"], request.max_hops)
            reached = (
                set(seed_ids)
                | set(secondary_ids)
                | structural_reached
                | {eid for result in analyses.values() for path in result.paths for eid in path.entity_ids}
            )
            reached.update(item["entity_id"] for item in products)
            cited_urls = initial_urls | {
                ref for link in architecture_links for ref in (link.get("source_references") or [])
                if isinstance(ref, str) and ref.startswith(("http://", "https://"))
            }
            matched_ids = {row.id for _, row in ranked if row.id in snapshot.entities_by_id}
            reported_values = _reported_values(db, snapshot, reached | matched_ids, cited_urls=cited_urls)
            recognized = []
            for spec, option in _model_options(db, snapshot, reached | matched_ids):
                models.append(option)
                if request.scenario and spec.model_id == request.scenario.model_id:
                    quantitative = _calculate_scenario(request.scenario, spec)
                elif not request.scenario and (parsed := _scenario_from_description(request.description, spec)):
                    recognized.append((parsed, spec))
            reference_models = _reference_models(db, snapshot, reached | matched_ids, {m["id"] for m in models})
            topic_findings = _topic_findings(
                db, snapshot, ranked, reached, cited_urls, analyses, architecture_links, selected.id
            )
            all_urls = cited_urls | {
                f["source_url"] for f in topic_findings
                if isinstance(f.get("source_url"), str) and f["source_url"].startswith(("http://", "https://"))
            } | {
                rv["source_url"] for rv in reported_values
                if isinstance(rv.get("source_url"), str) and rv["source_url"].startswith(("http://", "https://"))
            }
            if all_urls - cited_urls:
                architecture_links, extra_struct = _architecture_links(
                    snapshot,
                    set(seed_ids) | set(secondary_ids),
                    max_hops=2,
                    extra_urls=all_urls,
                )
                structural_reached.update(extra_struct)
                reached.update(extra_struct)
            related_documents = _related_documents(
                db, analyses, architecture_links, reported_values, reference_models, topic_findings=topic_findings
            )
            if len(recognized) == 1:
                applied_scenario, spec = recognized[0]
                quantitative = _calculate_scenario(applied_scenario, spec)
            if request.scenario and quantitative is None:
                quantitative = {"issue": "The selected model is unavailable for this analysis."}
            if models and not request.scenario and not research_query and quantitative is None and len(recognized) > 1:
                quantitative = {"issue": "More than one model matches those quantities. Choose the applicable model."}
            needs_model = not models and not reference_models and re.search(
                r"\b(?:how much|how (?:do|does)\b.{0,120}\baffect|calculate|estimate|quantify|equation|numerical|percentage)\b",
                request.description, re.I,
            )
            application_scope = re.search(r"\b(?:in|for)\s+([^.!?;]{4,120})", request.description, re.I)
            missing_scope = False
            if application_scope:
                raw_scope = _words(application_scope[1])
                trimmed_scope = tuple(w for w in raw_scope if w not in _SCOPE_FILLERS)
                norm_scope = _normalize_scope_tokens(trimmed_scope)
                # Confirm the named application in the literal evidence, products, or related sources.
                if len(norm_scope) >= 2:
                    raw_corpus = [item["name"] for item in products]
                    raw_corpus.extend(
                        passage for result in analyses.values()
                        for path in result.paths for step in path.steps for passage in step.supporting_passages
                    )
                    raw_corpus.extend(
                        passage for link in architecture_links for passage in link.get("supporting_passages", [])
                    )
                    raw_corpus.extend(
                        val.get("passage") or "" for val in reported_values
                    )
                    raw_corpus.extend(doc_item["title"] for doc_item in related_documents)
                    if selected_entity.get("description") and (any(r.paths for r in analyses.values()) or architecture_links):
                        raw_corpus.append(selected_entity["description"])
                    scope_phrase = " ".join(norm_scope)
                    scope_token_set = set(norm_scope)
                    norm_entries = [_normalize_scope_tokens(_words(text)) for text in raw_corpus if text]
                    scope_found = any(
                        scope_phrase in " ".join(tokens) or scope_token_set.issubset(set(tokens))
                        for tokens in norm_entries
                    )
                    missing_scope = not scope_found
                    application_supported = not missing_scope
            if needs_model:
                gaps.append({"message": "No applicable equation was found for the requested parameter or calculation."})
            if missing_scope:
                gaps.append({"message": "The available evidence does not establish an impact for the application named in the request."})
            if not request.scenario and (needs_model or missing_scope):
                research_query = _research_topic(request.description)

            # An equation can solve for an input, but it cannot establish
            # which physical or design requirements apply in the graph.
            if not request.scenario and quantitative is None:
                if not analyses["backward"].paths:
                    research_query = _research_topic(
                        f"{selected.name} design constraints and operating limits. {request.description}"
                    )
                elif not analyses["forward"].paths:
                    research_query = _research_topic(
                        f"{selected.name} downstream effects and performance. {request.description}"
                    )
        else:
            related_documents = _related_documents(db, analyses, architecture_links, [], [])
        subgraph = _build_subgraph(
            snapshot,
            selected.id,
            analyses,
            products,
            matches,
            architecture_links=architecture_links,
            extra_node_ids=list(seed_ids) + list(secondary_ids),
        )
        summary = _analyze_summary(
            selected,
            snapshot,
            analyses,
            products,
            models,
            reported_values,
            subgraph,
            architecture_links=architecture_links,
            reference_models=reference_models,
            related_documents=related_documents,
            topic_findings=topic_findings,
        )
    elif request.entity_id:
        gaps = [{"message": "The selected entity is no longer available as approved knowledge. Choose another result or search again."}]
    elif matches:
        gaps = [{"message": "Choose a matching entity to trace it, or research the original question if none fits."}]
        research_query = _research_topic(request.description)
    else:
        gaps = [{"message": "No approved graph entity matches the description. Search for evidence on the technology or component involved."}]
        research_query = _research_topic(request.description)

    return {
        "matches": matches,
        "selected_entity_id": selected.id if selected else None,
        "selected_entity": selected_entity,
        "summary": summary,
        "subgraph": subgraph,
        "analysis": analysis,
        "analyses": analyses,
        "architecture_links": architecture_links,
        "topic_findings": topic_findings,
        "related_products": products,
        "reported_values": reported_values,
        "models": models,
        "reference_models": reference_models,
        "related_documents": related_documents,
        "quantitative": quantitative,
        "scenario": applied_scenario,
        "gaps": gaps,
        "research_query": research_query,
        "application_supported": application_supported,
    }
