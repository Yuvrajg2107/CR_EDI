"""Forward Engineering Impact Analysis Engine (causal directed traversal + quantitative propagation)."""

from collections import deque
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.graph.manager import graph_manager
from app.models.database import ExtractedEntityModel, MathematicalModelModel
from app.models.schemas import ForwardImpactResult
from app.reasoning.contracts import (
    EpistemicStatus,
    QuantityValue,
    ReasoningForwardRequest,
    ReasoningPath,
    ReasoningResult,
    ReasoningStep,
    UnresolvedItem,
)
from app.reasoning.errors import ReasoningError, ReasoningStatusCode
from app.reasoning.ranking import RANKING_POLICY_VERSION, rank_paths
from app.reasoning.repository_adapter import KnowledgeSnapshot, SnapshotEdge
from app.reasoning.semantics import get_predicate_semantics
from app.reasoning.sensitivity import compute_local_sensitivity
from app.reasoning.solver import evaluate_model_spec
from app.reasoning.units import convert_quantity


# Predicates that propagate influence from source -> target when moving upward, vs target -> source
UPWARD_OUTGOING_PREDICATES = {
    "part_of", "drives", "controls", "influences", "produces", "enables",
    "emits", "absorbs", "converts", "transmits", "conducts", "dissipates_heat",
    "interacts_with", "connected_to",
}
UPWARD_INCOMING_PREDICATES = {
    "contains", "consists_of", "made_of", "fabricated_from", "governed_by",
    "constrained_by", "characterized_by", "is_modelled_by", "depends_on",
}

LAYER_RANK = {
    "Layer 1: Product": 1,
    "Layer 2: Subsystem": 2,
    "Layer 3: Component": 3,
    "Layer 4: Material": 4,
    "Layer 5: Physical/Chemical Principle": 5,
    "Layer 6: Mathematical Model": 6,
}


class ForwardImpactEngine:
    """
    Analyzes how a change at a lower layer (e.g., Material, Principle, Component)
    propagates upward along verified directional dependencies to Subsystems and Products.
    """

    def __init__(self, gm=graph_manager):
        self.gm = gm

    def _causal_upward_neighbors(self, node: str) -> List[Dict[str, Any]]:
        g = self.gm.graph
        cur_rank = LAYER_RANK.get(g.nodes[node].get("layer", ""), 99)
        nbrs: List[Dict[str, Any]] = []

        # Outgoing causal edges (e.g. Component part_of Subsystem, Material enables Component)
        for tgt in g.successors(node):
            edge = g.get_edge_data(node, tgt) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            pred = edge.get("predicate", "")
            tgt_rank = LAYER_RANK.get(g.nodes[tgt].get("layer", ""), 99)
            if pred in UPWARD_OUTGOING_PREDICATES or tgt_rank <= cur_rank:
                nbrs.append({"node": tgt, "edge": edge, "from": node, "to": tgt})

        # Incoming structural/dependency edges (e.g. Product contains Subsystem, Component made_of Material)
        for src in g.predecessors(node):
            edge = g.get_edge_data(src, node) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            pred = edge.get("predicate", "")
            src_rank = LAYER_RANK.get(g.nodes[src].get("layer", ""), 99)
            if pred in UPWARD_INCOMING_PREDICATES and src_rank <= cur_rank:
                nbrs.append({"node": src, "edge": edge, "from": node, "to": src})

        return nbrs

    def _fetch_approved_models(self, entity_names: Set[str], db: Optional[Session] = None) -> List[str]:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            ents = (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.name.in_(list(entity_names)), ExtractedEntityModel.review_status == "APPROVED")
                .all()
            )
            ent_ids = {e.id for e in ents}
            models = (
                db.query(MathematicalModelModel)
                .filter(MathematicalModelModel.review_status == "APPROVED")
                .all()
            )
            matched: List[str] = []
            lower_names = {n.lower() for n in entity_names}
            for m in models:
                if (m.entity_id and m.entity_id in ent_ids) or any(
                    word in (m.model_name + " " + (m.assumptions or "")).lower()
                    for name in lower_names
                    for word in name.split()
                    if len(word) > 3
                ):
                    matched.append(f"{m.model_name}: {m.equation}")
            return list(dict.fromkeys(matched))
        except Exception:
            return []
        finally:
            if close_db:
                db.close()

    def analyze_impact(
        self,
        starting_entity: str,
        property_change_description: str,
        db: Optional[Session] = None,
    ) -> ForwardImpactResult:
        g = self.gm.graph

        if not g.has_node(starting_entity):
            return ForwardImpactResult(
                starting_entity=starting_entity,
                starting_layer="Unknown (Not in approved graph)",
                parameter_or_property_change=property_change_description,
                propagation_paths=[],
                subsystem_impacts=[],
                product_performance_impacts=[],
                supporting_equations=[],
                evidence_trail=[],
            )

        start_layer = g.nodes[starting_entity].get("layer", "Unknown")
        propagation_paths: List[List[Dict[str, Any]]] = []
        affected_subsystems: Dict[str, Dict[str, Any]] = {}
        affected_products: Dict[str, Dict[str, Any]] = {}
        evidence_trail: List[Dict[str, Any]] = []
        visited_entities: Set[str] = {starting_entity}

        # Cycle-safe BFS up to depth 5
        queue = deque([(starting_entity, [], {starting_entity})])
        while queue and len(propagation_paths) < 10:
            curr, path_steps, seen = queue.popleft()
            curr_layer = g.nodes[curr].get("layer", "")

            if curr != starting_entity:
                if "Subsystem" in curr_layer and curr not in affected_subsystems:
                    affected_subsystems[curr] = {
                        "subsystem": curr,
                        "observed_impact": (
                            f"Affected by '{property_change_description}' in {starting_entity} "
                            f"across {len(path_steps)} verified transition(s)."
                        ),
                    }
                elif "Product" in curr_layer:
                    if path_steps:
                        propagation_paths.append(path_steps)
                    if curr not in affected_products:
                        affected_products[curr] = {
                            "product": curr,
                            "mechanism": f"Causal propagation from {starting_entity} via {len(path_steps)} verified edge(s).",
                            "confidence": 0.85,
                        }

            if len(path_steps) >= 5:
                continue

            for step in self._causal_upward_neighbors(curr):
                nxt = step["node"]
                if nxt in seen:
                    continue  # Cycle guard
                visited_entities.add(nxt)
                edge = step["edge"]
                ev_text = edge.get("evidence_passage", "")
                if ev_text:
                    evidence_trail.append({"link": f"{step['from']} -> {step['to']}", "passage": ev_text})
                new_step = {
                    "from": step["from"],
                    "to": step["to"],
                    "predicate": edge.get("predicate", "influences"),
                    "explanation": edge.get("explanation", ""),
                    "evidence": ev_text,
                }
                queue.append((nxt, path_steps + [new_step], seen | {nxt}))

        equations = self._fetch_approved_models(visited_entities, db=db)

        return ForwardImpactResult(
            starting_entity=starting_entity,
            starting_layer=start_layer,
            parameter_or_property_change=property_change_description,
            propagation_paths=propagation_paths[:5],
            subsystem_impacts=list(affected_subsystems.values()),
            product_performance_impacts=list(affected_products.values()),
            supporting_equations=equations,
            evidence_trail=evidence_trail[:10],
        )

    def analyze_quantitative(
        self,
        request: ReasoningForwardRequest,
        snapshot: KnowledgeSnapshot,
    ) -> ReasoningResult:
        """
        Mechanism-aware, unit-checked, evidence-grounded quantitative & qualitative
        forward impact propagation on an immutable KnowledgeSnapshot (WP4).
        """
        req_id = str(uuid.uuid4())
        t0 = time.monotonic()

        start_eid = snapshot.resolve_entity_id(request.start_entity_id, request.start_entity_name)
        if not start_eid:
            return ReasoningResult(
                request_id=req_id,
                scenario_id=request.scenario_id,
                graph_snapshot_id=snapshot.snapshot_id,
                direction="forward",
                status="unresolved",
                epistemic_status=EpistemicStatus.UNRESOLVED,
                approved_only=request.approved_only,
                fixture_only=snapshot.fixture_only,
                ranking_unit="path",
                ranking_policy_version=RANKING_POLICY_VERSION,
                unresolved=[
                    UnresolvedItem(
                        entity_id=request.start_entity_id,
                        parameter_id=request.start_parameter_id,
                        code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                        reason="Starting entity not found in approved knowledge snapshot.",
                    )
                ],
            )

        # Compute initial baseline & modified state for start_parameter_id
        base_start = request.baseline.get(request.start_parameter_id)
        init_base_state: Dict[str, QuantityValue] = dict(request.baseline)
        init_chg_state: Dict[str, QuantityValue] = dict(request.baseline)
        try:
            if request.change.kind == "absolute_value":
                init_chg_state[request.start_parameter_id] = QuantityValue(
                    value=request.change.value, unit=request.change.unit
                )
            elif request.change.kind == "delta":
                if base_start is None:
                    raise ReasoningError(ReasoningStatusCode.MISSING_INPUT, f"Baseline required for delta on '{request.start_parameter_id}'.")
                d_val, _ = convert_quantity(request.change.value, request.change.unit, base_start.unit)
                init_chg_state[request.start_parameter_id] = QuantityValue(value=base_start.value + d_val, unit=base_start.unit)
            elif request.change.kind == "relative_pct":
                if base_start is None:
                    raise ReasoningError(ReasoningStatusCode.MISSING_INPUT, f"Baseline required for relative_pct on '{request.start_parameter_id}'.")
                if abs(base_start.value) < 1e-15:
                    raise ReasoningError(ReasoningStatusCode.INVALID_DOMAIN, f"Relative percentage change undefined at zero baseline for '{request.start_parameter_id}'.")
                init_chg_state[request.start_parameter_id] = QuantityValue(
                    value=base_start.value * (1.0 + request.change.value / 100.0),
                    unit=base_start.unit,
                )
        except ReasoningError as exc:
            return ReasoningResult(
                request_id=req_id,
                scenario_id=request.scenario_id,
                graph_snapshot_id=snapshot.snapshot_id,
                direction="forward",
                status="unresolved",
                epistemic_status=EpistemicStatus.UNRESOLVED,
                approved_only=request.approved_only,
                fixture_only=snapshot.fixture_only,
                ranking_unit="path",
                ranking_policy_version=RANKING_POLICY_VERSION,
                unresolved=[UnresolvedItem(parameter_id=request.start_parameter_id, code=exc.code, reason=exc.message)],
            )

        # Build deterministic adjacency for causal forward edges
        sorted_edges = sorted(snapshot.edges, key=lambda e: e.id)

        def _outgoing_causal(eid: str) -> List[Tuple[SnapshotEdge, str, str]]:
            out: List[Tuple[SnapshotEdge, str, str]] = []
            for e in sorted_edges:
                sem = get_predicate_semantics(e.predicate)
                if not sem.forward_allowed:
                    continue
                if sem.forward_direction == "source_to_target" and e.source_id == eid:
                    out.append((e, e.target_id, sem.category))
                elif sem.forward_direction == "target_to_source" and e.target_id == eid:
                    out.append((e, e.source_id, sem.category))
            return out

        # Queue entries: (curr_eid, steps, seen_in_path, base_state, chg_state, quant_ok_so_far)
        queue: deque = deque([(start_eid, [], {start_eid}, init_base_state, init_chg_state, True)])
        completed_paths: List[ReasoningPath] = []
        unresolved_items: List[UnresolvedItem] = []
        truncated = False
        trunc_reason: Optional[str] = None
        structural_skipped = 0

        while queue:
            if (time.monotonic() - t0) > request.timeout_seconds:
                truncated = True
                trunc_reason = f"Execution timeout ({request.timeout_seconds}s) exceeded."
                break
            if len(completed_paths) >= request.max_paths:
                truncated = True
                trunc_reason = f"Maximum returned paths ({request.max_paths}) reached."
                break

            curr_eid, steps, seen, base_state, chg_state, quant_ok = queue.popleft()

            # Check structural-only neighbors purely for diagnostic count
            for e in sorted_edges:
                if e.source_id == curr_eid or e.target_id == curr_eid:
                    if not get_predicate_semantics(e.predicate).forward_allowed:
                        structural_skipped += 1

            next_links = _outgoing_causal(curr_eid)
            is_terminal = (len(steps) >= request.max_hops) or (not next_links)
            if steps and (is_terminal or (request.target_scope and curr_eid in request.target_scope)):
                unres_cnt = sum(1 for s in steps if s.status_code != ReasoningStatusCode.OK)
                has_quant = any(s.calculation is not None and s.calculation.status_code == ReasoningStatusCode.OK for s in steps)
                if unres_cnt > 0 and has_quant:
                    ep_stat = EpistemicStatus.PARTIALLY_UNRESOLVED
                elif unres_cnt > 0:
                    ep_stat = EpistemicStatus.UNRESOLVED
                elif has_quant:
                    ep_stat = EpistemicStatus.SUPPORTED_CONDITIONAL
                else:
                    ep_stat = EpistemicStatus.QUALITATIVE_SUPPORTED

                ent_ids = [steps[0].from_entity_id] + [s.to_entity_id for s in steps]
                ent_names = [steps[0].from_entity_name] + [s.to_entity_name for s in steps]
                completed_paths.append(
                    ReasoningPath(
                        rank=0,
                        path_id=f"fwd-path-{len(completed_paths)+1:02d}",
                        epistemic_status=ep_stat,
                        entity_ids=ent_ids,
                        entity_names=ent_names,
                        relationship_ids=[s.relationship_id for s in steps],
                        unresolved_step_count=unres_cnt,
                        steps=steps,
                        summary=f"{' -> '.join(ent_names)} ({ep_stat.value})",
                    )
                )
                if len(steps) >= request.max_hops:
                    if next_links:
                        truncated = True
                        trunc_reason = f"Maximum hop depth ({request.max_hops}) reached."
                    continue

            if len(steps) >= request.max_hops:
                continue

            for edge, nxt_eid, sem_cat in next_links:
                if nxt_eid in seen:
                    continue  # Path-local cycle guard (preserves alternate paths!)
                if len(queue) >= request.max_frontier:
                    truncated = True
                    trunc_reason = f"Maximum frontier size ({request.max_frontier}) reached."
                    break

                from_name = snapshot.entities_by_id[curr_eid]["name"]
                to_name = snapshot.entities_by_id[nxt_eid]["name"]

                if request.approved_only and edge.review_status != "APPROVED":
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=from_name,
                        to_entity_id=nxt_eid,
                        to_entity_name=to_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="OUTGOING",
                        mechanism=edge.explanation or edge.predicate,
                        evidence_ids=edge.evidence_ids,
                        validation_status=edge.review_status,
                        status_code=ReasoningStatusCode.UNAPPROVED_MODEL,
                        unresolved_reason=f"Relationship '{edge.id}' has status '{edge.review_status}'.",
                    )
                    unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.UNAPPROVED_MODEL, reason=step.unresolved_reason))
                    queue.append((nxt_eid, steps + [step], seen | {nxt_eid}, base_state, chg_state, False))
                    continue

                if edge.has_conflict:
                    reason = f"Conflicting scientific evidence on relationship '{edge.id}'."
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=from_name,
                        to_entity_id=nxt_eid,
                        to_entity_name=to_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="OUTGOING",
                        mechanism=edge.explanation or edge.predicate,
                        evidence_ids=edge.evidence_ids,
                        source_references=edge.source_references,
                        supporting_passages=edge.supporting_passages,
                        validation_status="CONFLICTING_EVIDENCE",
                        status_code=ReasoningStatusCode.CONFLICTING_EVIDENCE,
                        unresolved_reason=reason,
                    )
                    unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.CONFLICTING_EVIDENCE, reason=reason))
                    queue.append((nxt_eid, steps + [step], seen | {nxt_eid}, base_state, chg_state, False))
                    continue

                # Quantitative model evaluation if edge binds a model and upstream numeric state is valid
                spec = snapshot.models.get(edge.model_id) if edge.model_id else None
                if spec is not None and quant_ok:
                    trace = evaluate_model_spec(
                        spec,
                        base_state,
                        changed_inputs=chg_state,
                        context=request.context,
                        approved_only=request.approved_only,
                    )
                    if trace.status_code == ReasoningStatusCode.OK and trace.baseline_output and trace.changed_output:
                        # Compute sensitivity for the active input parameter if applicable
                        try:
                            active_param = edge.input_parameter_id or request.start_parameter_id
                            trace.sensitivity = compute_local_sensitivity(
                                spec, base_state, active_param, context=request.context, approved_only=request.approved_only
                            )
                        except ReasoningError:
                            pass

                        delta_v = trace.absolute_delta.value if trace.absolute_delta else 0.0
                        eff_sign = "positive" if delta_v > 0 else ("negative" if delta_v < 0 else "zero")
                        new_base = dict(base_state)
                        new_chg = dict(chg_state)
                        new_base[spec.output.parameter_id] = trace.baseline_output
                        new_chg[spec.output.parameter_id] = trace.changed_output

                        step = ReasoningStep(
                            relationship_id=edge.id,
                            from_entity_id=curr_eid,
                            from_entity_name=from_name,
                            to_entity_id=nxt_eid,
                            to_entity_name=to_name,
                            predicate=edge.predicate,
                            semantic_category=sem_cat,
                            direction="OUTGOING",
                            mechanism=edge.explanation or spec.model_name,
                            parameter_id=spec.output.parameter_id,
                            effect_sign=eff_sign,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            calculation=trace,
                            evidence_ids=list(dict.fromkeys(edge.evidence_ids + spec.evidence_ids)),
                            source_references=edge.source_references,
                            supporting_passages=edge.supporting_passages,
                            validation_status=edge.review_status,
                            assumptions=spec.assumptions,
                            checks=trace.checks,
                            status_code=ReasoningStatusCode.OK,
                        )
                        queue.append((nxt_eid, steps + [step], seen | {nxt_eid}, new_base, new_chg, True))
                    else:
                        reason = trace.error_detail or f"Calculation failed with {trace.status_code.value}."
                        step = ReasoningStep(
                            relationship_id=edge.id,
                            from_entity_id=curr_eid,
                            from_entity_name=from_name,
                            to_entity_id=nxt_eid,
                            to_entity_name=to_name,
                            predicate=edge.predicate,
                            semantic_category=sem_cat,
                            direction="OUTGOING",
                            mechanism=edge.explanation or spec.model_name,
                            parameter_id=spec.output.parameter_id,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            calculation=trace,
                            evidence_ids=list(dict.fromkeys(edge.evidence_ids + spec.evidence_ids)),
                            source_references=edge.source_references,
                            supporting_passages=edge.supporting_passages,
                            validation_status=edge.review_status,
                            assumptions=spec.assumptions,
                            checks=trace.checks,
                            status_code=trace.status_code,
                            unresolved_reason=reason,
                        )
                        unresolved_items.append(UnresolvedItem(relationship_id=edge.id, parameter_id=spec.output.parameter_id, code=trace.status_code, reason=reason))
                        queue.append((nxt_eid, steps + [step], seen | {nxt_eid}, base_state, chg_state, False))
                elif spec is not None and not quant_ok:
                    reason = "Upstream step was unresolved or non-quantitative; numeric propagation halted."
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=from_name,
                        to_entity_id=nxt_eid,
                        to_entity_name=to_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="OUTGOING",
                        mechanism=edge.explanation or spec.model_name,
                        parameter_id=spec.output.parameter_id,
                        model_id=spec.model_id,
                        model_version=spec.version,
                        evidence_ids=edge.evidence_ids,
                        validation_status=edge.review_status,
                        status_code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                        unresolved_reason=reason,
                    )
                    unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY, reason=reason))
                    queue.append((nxt_eid, steps + [step], seen | {nxt_eid}, base_state, chg_state, False))
                else:
                    # Qualitative supported causal step (no fabricated magnitude!)
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=from_name,
                        to_entity_id=nxt_eid,
                        to_entity_name=to_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="OUTGOING",
                        mechanism=edge.explanation or f"Qualitative causal dependency ({edge.predicate})",
                        parameter_id=edge.output_parameter_id,
                        effect_sign=edge.effect_sign,
                        evidence_ids=edge.evidence_ids,
                        source_references=edge.source_references,
                        supporting_passages=edge.supporting_passages,
                        validation_status=edge.review_status,
                        status_code=ReasoningStatusCode.OK,
                    )
                    queue.append((nxt_eid, steps + [step], seen | {nxt_eid}, base_state, chg_state, False))

        ranked = rank_paths(completed_paths)
        if not ranked and not unresolved_items:
            msg = "No causal or parameter-dependency propagation paths found from starting entity."
            if structural_skipped > 0:
                msg += f" ({structural_skipped} structural-only link(s) excluded from causal propagation.)"
            unresolved_items.append(
                UnresolvedItem(
                    entity_id=start_eid,
                    parameter_id=request.start_parameter_id,
                    code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                    reason=msg,
                )
            )

        overall_ep = ranked[0].epistemic_status if ranked else EpistemicStatus.UNRESOLVED
        overall_stat = "completed" if ranked else "unresolved"

        return ReasoningResult(
            request_id=req_id,
            scenario_id=request.scenario_id,
            graph_snapshot_id=snapshot.snapshot_id,
            direction="forward",
            status=overall_stat,
            epistemic_status=overall_ep,
            approved_only=request.approved_only,
            fixture_only=snapshot.fixture_only,
            ranking_unit="path",
            ranking_policy_version=RANKING_POLICY_VERSION,
            paths=ranked,
            unresolved=unresolved_items,
            search_truncated=truncated,
            truncation_reason=trunc_reason,
            execution_budget={
                "max_hops": request.max_hops,
                "max_paths": request.max_paths,
                "max_frontier": request.max_frontier,
                "elapsed_ms": round((time.monotonic() - t0) * 1000, 2),
                "structural_links_excluded": structural_skipped,
            },
        )


forward_impact_engine = ForwardImpactEngine()
