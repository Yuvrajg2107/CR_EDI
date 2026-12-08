"""Backward Engineering Constraint Analysis Engine (evidence-grounded + constraint solving)."""

from collections import deque
import json
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.graph.manager import graph_manager
from app.models.database import ExtractedEntityModel, ExtractedPropertyModel, MathematicalModelModel
from app.models.schemas import BackwardConstraintResult
from app.reasoning.contracts import (
    BackwardCandidateResult,
    EpistemicStatus,
    ReasoningBackwardRequest,
    ReasoningPath,
    ReasoningResult,
    ReasoningStep,
    QuantityValue,
    UnresolvedItem,
)
from app.reasoning.errors import ReasoningStatusCode
from app.reasoning.ranking import RANKING_POLICY_VERSION, rank_paths
from app.reasoning.repository_adapter import KnowledgeSnapshot, SnapshotEdge
from app.reasoning.semantics import get_predicate_semantics
from app.reasoning.solver import solve_for_unknown


DOWNWARD_OUTGOING_PREDICATES = {
    "contains", "consists_of", "made_of", "fabricated_from",
    "governed_by", "constrained_by", "characterized_by", "is_modelled_by", "depends_on",
}
DOWNWARD_INCOMING_PREDICATES = {"part_of", "drives", "controls", "enables"}


class BackwardConstraintEngine:
    """
    Traces top-level product requirements/limitations downward through verified
    subsystems, components, materials, physical principles, and approved models.
    Never invents hardcoded fallback bottlenecks when data is absent.
    """

    def __init__(self, gm=graph_manager):
        self.gm = gm

    def _downward_neighbors(self, node: str) -> List[Dict[str, Any]]:
        g = self.gm.graph
        nbrs: List[Dict[str, Any]] = []
        for tgt in g.successors(node):
            edge = g.get_edge_data(node, tgt) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            if edge.get("predicate", "") in DOWNWARD_OUTGOING_PREDICATES:
                nbrs.append({"node": tgt, "edge": edge, "from": node, "to": tgt})
        for src in g.predecessors(node):
            edge = g.get_edge_data(src, node) or {}
            if edge.get("review_status", "APPROVED") != "APPROVED":
                continue
            if edge.get("predicate", "") in DOWNWARD_INCOMING_PREDICATES:
                nbrs.append({"node": src, "edge": edge, "from": src, "to": node})
        return nbrs

    def analyze_bottleneck(
        self,
        product_name: str,
        limitation_description: str,
        db: Optional[Session] = None,
    ) -> BackwardConstraintResult:
        g = self.gm.graph

        subsystems: List[Dict[str, Any]] = []
        components: List[Dict[str, Any]] = []
        materials: List[Dict[str, Any]] = []
        principles: List[Dict[str, Any]] = []
        math_params: List[Dict[str, Any]] = []
        evidence_trail: List[Dict[str, Any]] = []
        reached_names: Set[str] = set()

        if g.has_node(product_name):
            seen = {product_name}
            q = deque([product_name])
            while q:
                curr = q.popleft()
                reached_names.add(curr)
                for step in self._downward_neighbors(curr):
                    nxt = step["node"]
                    edge = step["edge"]
                    if edge.get("evidence_passage"):
                        evidence_trail.append({
                            "link": f"{step['from']} -> {step['to']}",
                            "predicate": edge.get("predicate"),
                            "passage": edge.get("evidence_passage"),
                        })
                    if nxt in seen:
                        continue
                    seen.add(nxt)
                    q.append(nxt)
                    data = g.nodes[nxt]
                    layer = data.get("layer", "")
                    if "Subsystem" in layer:
                        subsystems.append({
                            "subsystem": nxt,
                            "bottleneck": f"Linked subsystem constrained under '{limitation_description}'.",
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })
                    elif "Component" in layer:
                        components.append({
                            "component": nxt,
                            "constraint": f"Component constraint traced from '{limitation_description}'.",
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })
                    elif "Material" in layer:
                        materials.append({
                            "material": nxt,
                            "property_limit": "Material property limits require quantitative datasheet/DB check.",
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })
                    elif "Principle" in layer:
                        principles.append({
                            "principle": nxt,
                            "mechanism": data.get("description", "Governing physical/chemical principle."),
                            "classification": "VERIFIED_GRAPH_DEPENDENCY",
                            "evidence": data.get("description", ""),
                        })

        # Fetch real approved properties & mathematical parameters from DB
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            if reached_names:
                ents = (
                    db.query(ExtractedEntityModel)
                    .filter(
                        ExtractedEntityModel.name.in_(list(reached_names)),
                        ExtractedEntityModel.review_status == "APPROVED",
                    )
                    .all()
                )
                ent_ids = [e.id for e in ents]
                if ent_ids:
                    props = (
                        db.query(ExtractedPropertyModel)
                        .filter(
                            ExtractedPropertyModel.entity_id.in_(ent_ids),
                            ExtractedPropertyModel.review_status == "APPROVED",
                        )
                        .all()
                    )
                    for p in props:
                        math_params.append({
                            "parameter": p.property_name,
                            "value": p.value,
                            "unit": p.unit or "",
                            "source": "APPROVED_ENTITY_PROPERTY",
                        })

                models = (
                    db.query(MathematicalModelModel)
                    .filter(MathematicalModelModel.review_status == "APPROVED")
                    .all()
                )
                lower_names = {n.lower() for n in reached_names}
                for m in models:
                    if (m.entity_id and m.entity_id in ent_ids) or any(
                        w in (m.model_name + " " + (m.assumptions or "")).lower()
                        for n in lower_names
                        for w in n.split()
                        if len(w) > 3
                    ):
                        vars_dict = json.loads(m.variables_json or "{}")
                        units_dict = json.loads(m.units_json or "{}")
                        for sym, desc in vars_dict.items():
                            math_params.append({
                                "parameter": desc,
                                "symbol": sym,
                                "unit": units_dict.get(sym, ""),
                                "model": m.model_name,
                                "source": "APPROVED_MATHEMATICAL_MODEL",
                            })
        except Exception:
            pass
        finally:
            if close_db:
                db.close()

        return BackwardConstraintResult(
            target_product_limitation=f"{product_name}: {limitation_description}",
            subsystem_bottlenecks=subsystems,
            component_constraints=components,
            material_property_limits=materials,
            governing_principles=principles,
            mathematical_parameters=math_params,
            evidence_trail=evidence_trail[:15],
        )

    def analyze_quantitative(
        self,
        request: ReasoningBackwardRequest,
        snapshot: KnowledgeSnapshot,
    ) -> ReasoningResult:
        """
        Constraint-aware upstream bottleneck & target reasoning (WP5).
        Solves 1-unknown models, filters by domain/bounds, and verifies by forward substitution.
        """
        req_id = str(uuid.uuid4())
        t0 = time.monotonic()

        target_eid = snapshot.resolve_entity_id(request.target.entity_id, request.target.entity_name)
        if not target_eid:
            return ReasoningResult(
                request_id=req_id,
                scenario_id=request.scenario_id,
                graph_snapshot_id=snapshot.snapshot_id,
                direction="backward",
                status="unresolved",
                epistemic_status=EpistemicStatus.UNRESOLVED,
                approved_only=request.approved_only,
                fixture_only=snapshot.fixture_only,
                ranking_unit="path",
                ranking_policy_version=RANKING_POLICY_VERSION,
                unresolved=[
                    UnresolvedItem(
                        entity_id=request.target.entity_id,
                        parameter_id=request.target.parameter_id,
                        code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                        reason="Target entity not found in approved knowledge snapshot.",
                    )
                ],
            )

        sorted_edges = sorted(snapshot.edges, key=lambda e: e.id)

        def _incoming_causal(eid: str) -> List[Tuple[SnapshotEdge, str, str]]:
            inc: List[Tuple[SnapshotEdge, str, str]] = []
            for e in sorted_edges:
                sem = get_predicate_semantics(e.predicate)
                if not sem.backward_allowed:
                    continue
                if sem.backward_direction == "target_to_source" and e.target_id == eid:
                    inc.append((e, e.source_id, sem.category))
                elif sem.backward_direction == "source_to_target" and e.source_id == eid:
                    inc.append((e, e.target_id, sem.category))
            return inc

        queue: deque = deque([(target_eid, [], {target_eid})])
        paths: List[ReasoningPath] = []
        candidates: List[BackwardCandidateResult] = []
        unresolved_items: List[UnresolvedItem] = []
        truncated = False
        trunc_reason: Optional[str] = None
        structural_skipped = 0

        while queue:
            if (time.monotonic() - t0) > request.timeout_seconds:
                truncated = True
                trunc_reason = f"Execution timeout ({request.timeout_seconds}s) exceeded."
                break
            if len(paths) >= request.max_paths:
                truncated = True
                trunc_reason = f"Maximum returned paths ({request.max_paths}) reached."
                break

            curr_eid, steps, seen = queue.popleft()
            for e in sorted_edges:
                if e.source_id == curr_eid or e.target_id == curr_eid:
                    if not get_predicate_semantics(e.predicate).backward_allowed:
                        structural_skipped += 1

            inc_links = _incoming_causal(curr_eid)
            if steps and (len(steps) >= request.max_hops or not inc_links):
                unres_cnt = sum(1 for s in steps if s.status_code != ReasoningStatusCode.OK)
                ep_stat = EpistemicStatus.SUPPORTED_CONDITIONAL if unres_cnt == 0 else EpistemicStatus.PARTIALLY_UNRESOLVED
                if not any(s.model_id for s in steps) and unres_cnt == 0:
                    ep_stat = EpistemicStatus.QUALITATIVE_SUPPORTED
                ent_ids = [steps[0].from_entity_id] + [s.to_entity_id for s in steps]
                ent_names = [steps[0].from_entity_name] + [s.to_entity_name for s in steps]
                paths.append(
                    ReasoningPath(
                        rank=0,
                        path_id=f"bwd-path-{len(paths)+1:02d}",
                        epistemic_status=ep_stat,
                        entity_ids=ent_ids,
                        entity_names=ent_names,
                        relationship_ids=[s.relationship_id for s in steps],
                        unresolved_step_count=unres_cnt,
                        steps=steps,
                        summary=f"Upstream from {ent_names[0]} -> {ent_names[-1]} ({ep_stat.value})",
                    )
                )
                if len(steps) >= request.max_hops:
                    if inc_links:
                        truncated = True
                        trunc_reason = f"Maximum hop depth ({request.max_hops}) reached."
                    continue

            if len(steps) >= request.max_hops:
                continue

            for edge, up_eid, sem_cat in inc_links:
                if up_eid in seen:
                    continue
                if len(queue) >= request.max_frontier:
                    truncated = True
                    trunc_reason = f"Maximum frontier size ({request.max_frontier}) reached."
                    break

                curr_name = snapshot.entities_by_id[curr_eid]["name"]
                up_name = snapshot.entities_by_id[up_eid]["name"]

                if request.approved_only and edge.review_status != "APPROVED":
                    reason = f"Relationship '{edge.id}' has status '{edge.review_status}'."
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=curr_name,
                        to_entity_id=up_eid,
                        to_entity_name=up_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="INCOMING",
                        mechanism=edge.explanation or edge.predicate,
                        evidence_ids=edge.evidence_ids,
                        validation_status=edge.review_status,
                        status_code=ReasoningStatusCode.UNAPPROVED_MODEL,
                        unresolved_reason=reason,
                    )
                    unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.UNAPPROVED_MODEL, reason=reason))
                    queue.append((up_eid, steps + [step], seen | {up_eid}))
                    continue

                if edge.has_conflict:
                    reason = f"Conflicting scientific evidence on relationship '{edge.id}'."
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=curr_name,
                        to_entity_id=up_eid,
                        to_entity_name=up_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="INCOMING",
                        mechanism=edge.explanation or edge.predicate,
                        evidence_ids=edge.evidence_ids,
                        validation_status="CONFLICTING_EVIDENCE",
                        status_code=ReasoningStatusCode.CONFLICTING_EVIDENCE,
                        unresolved_reason=reason,
                    )
                    unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.CONFLICTING_EVIDENCE, reason=reason))
                    queue.append((up_eid, steps + [step], seen | {up_eid}))
                    continue

                spec = snapshot.models.get(edge.model_id) if edge.model_id else None
                if spec is not None and spec.output.parameter_id == request.target.parameter_id:
                    # Identify adjustable unknowns vs missing fixed values
                    adj_matching = [
                        inp for inp in spec.inputs
                        if inp.parameter_id in request.adjustable_parameters or inp.symbol in request.adjustable_parameters
                    ]
                    if len(adj_matching) == 0:
                        reason = f"No adjustable parameter specified among inputs {[i.parameter_id for i in spec.inputs]}."
                        unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY, reason=reason))
                        step = ReasoningStep(
                            relationship_id=edge.id,
                            from_entity_id=curr_eid,
                            from_entity_name=curr_name,
                            to_entity_id=up_eid,
                            to_entity_name=up_name,
                            predicate=edge.predicate,
                            semantic_category=sem_cat,
                            direction="INCOMING",
                            mechanism=edge.explanation or spec.model_name,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            status_code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                            unresolved_reason=reason,
                        )
                        queue.append((up_eid, steps + [step], seen | {up_eid}))
                        continue

                    if len(adj_matching) > 1:
                        reason = f"Underdetermined: multiple adjustable unknowns {[i.parameter_id for i in adj_matching]} without additional equations."
                        unresolved_items.append(UnresolvedItem(relationship_id=edge.id, code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY, reason=reason))
                        candidates.append(
                            BackwardCandidateResult(
                                rank=len(candidates) + 1,
                                parameter_id=",".join(i.parameter_id for i in adj_matching),
                                entity_id=up_eid,
                                entity_name=up_name,
                                epistemic_status=EpistemicStatus.UNRESOLVED,
                                status_code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                                model_id=spec.model_id,
                                model_version=spec.version,
                                evidence_ids=list(dict.fromkeys(edge.evidence_ids + spec.evidence_ids)),
                                assumptions=spec.assumptions,
                                limitations=[reason],
                            )
                        )
                        step = ReasoningStep(
                            relationship_id=edge.id,
                            from_entity_id=curr_eid,
                            from_entity_name=curr_name,
                            to_entity_id=up_eid,
                            to_entity_name=up_name,
                            predicate=edge.predicate,
                            semantic_category=sem_cat,
                            direction="INCOMING",
                            mechanism=edge.explanation or spec.model_name,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            status_code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                            unresolved_reason=reason,
                        )
                        queue.append((up_eid, steps + [step], seen | {up_eid}))
                        continue

                    unknown_inp = adj_matching[0]
                    solve_res = solve_for_unknown(
                        spec=spec,
                        target_operator=request.target.operator,
                        target_value=QuantityValue(value=request.target.value, unit=request.target.unit),
                        known_inputs=request.fixed_values,
                        unknown_param_id=unknown_inp.parameter_id,
                        unknown_bounds=request.bounds.get(unknown_inp.parameter_id) or request.bounds.get(unknown_inp.symbol),
                        context=request.context,
                        approved_only=request.approved_only,
                    )
                    sc: ReasoningStatusCode = solve_res["status_code"]
                    if sc == ReasoningStatusCode.OK:
                        cand = BackwardCandidateResult(
                            rank=len(candidates) + 1,
                            parameter_id=unknown_inp.parameter_id,
                            entity_id=up_eid,
                            entity_name=up_name,
                            epistemic_status=EpistemicStatus.SUPPORTED_CONDITIONAL,
                            status_code=ReasoningStatusCode.OK,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            target_operator=request.target.operator,
                            target_normalized=QuantityValue(value=request.target.value, unit=request.target.unit),
                            required_operator=solve_res["required_operator"],
                            required_value=solve_res["required_value"],
                            feasible_interval=solve_res["feasible_interval"],
                            roots=solve_res["roots"],
                            forward_verified=solve_res["forward_verified"],
                            forward_verification_output=solve_res["forward_verification_output"],
                            residual=solve_res["residual"],
                            evidence_ids=list(dict.fromkeys(edge.evidence_ids + spec.evidence_ids)),
                            assumptions=spec.assumptions,
                            checks=solve_res["checks"],
                            limitations=["Conditional on model assumptions and fixed inputs; does not prove commercial material availability."],
                        )
                        candidates.append(cand)
                        step = ReasoningStep(
                            relationship_id=edge.id,
                            from_entity_id=curr_eid,
                            from_entity_name=curr_name,
                            to_entity_id=up_eid,
                            to_entity_name=up_name,
                            predicate=edge.predicate,
                            semantic_category=sem_cat,
                            direction="INCOMING",
                            mechanism=edge.explanation or spec.model_name,
                            parameter_id=unknown_inp.parameter_id,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            evidence_ids=cand.evidence_ids,
                            assumptions=spec.assumptions,
                            checks=solve_res["checks"],
                            status_code=ReasoningStatusCode.OK,
                        )
                        queue.append((up_eid, steps + [step], seen | {up_eid}))
                    else:
                        ep = EpistemicStatus.INFEASIBLE if sc == ReasoningStatusCode.NO_FEASIBLE_SOLUTION else EpistemicStatus.UNRESOLVED
                        detail = solve_res.get("detail", sc.value)
                        unresolved_items.append(UnresolvedItem(relationship_id=edge.id, parameter_id=unknown_inp.parameter_id, code=sc, reason=detail))
                        candidates.append(
                            BackwardCandidateResult(
                                rank=len(candidates) + 1,
                                parameter_id=unknown_inp.parameter_id,
                                entity_id=up_eid,
                                entity_name=up_name,
                                epistemic_status=ep,
                                status_code=sc,
                                model_id=spec.model_id,
                                model_version=spec.version,
                                roots=solve_res.get("roots", []),
                                evidence_ids=list(dict.fromkeys(edge.evidence_ids + spec.evidence_ids)),
                                assumptions=spec.assumptions,
                                checks=solve_res.get("checks", []),
                                limitations=[detail],
                            )
                        )
                        step = ReasoningStep(
                            relationship_id=edge.id,
                            from_entity_id=curr_eid,
                            from_entity_name=curr_name,
                            to_entity_id=up_eid,
                            to_entity_name=up_name,
                            predicate=edge.predicate,
                            semantic_category=sem_cat,
                            direction="INCOMING",
                            mechanism=edge.explanation or spec.model_name,
                            parameter_id=unknown_inp.parameter_id,
                            model_id=spec.model_id,
                            model_version=spec.version,
                            status_code=sc,
                            unresolved_reason=detail,
                        )
                        queue.append((up_eid, steps + [step], seen | {up_eid}))
                else:
                    step = ReasoningStep(
                        relationship_id=edge.id,
                        from_entity_id=curr_eid,
                        from_entity_name=curr_name,
                        to_entity_id=up_eid,
                        to_entity_name=up_name,
                        predicate=edge.predicate,
                        semantic_category=sem_cat,
                        direction="INCOMING",
                        mechanism=edge.explanation or f"Qualitative upstream influence ({edge.predicate})",
                        evidence_ids=edge.evidence_ids,
                        source_references=edge.source_references,
                        supporting_passages=edge.supporting_passages,
                        validation_status=edge.review_status,
                        status_code=ReasoningStatusCode.OK,
                    )
                    queue.append((up_eid, steps + [step], seen | {up_eid}))

        ranked = rank_paths(paths)
        if any(c.status_code == ReasoningStatusCode.OK for c in candidates):
            overall_stat = "completed"
            overall_ep = EpistemicStatus.SUPPORTED_CONDITIONAL
        elif candidates and all(c.status_code == ReasoningStatusCode.NO_FEASIBLE_SOLUTION for c in candidates):
            overall_stat = "infeasible"
            overall_ep = EpistemicStatus.INFEASIBLE
        elif ranked and all(p.epistemic_status == EpistemicStatus.QUALITATIVE_SUPPORTED for p in ranked):
            overall_stat = "completed"
            overall_ep = EpistemicStatus.QUALITATIVE_SUPPORTED
        else:
            overall_stat = "unresolved"
            overall_ep = EpistemicStatus.UNRESOLVED

        if not ranked and not candidates and not unresolved_items:
            msg = "No incoming causal or constraint-dependency paths found for target entity."
            if structural_skipped > 0:
                msg += f" ({structural_skipped} structural-only link(s) excluded.)"
            unresolved_items.append(UnresolvedItem(entity_id=target_eid, parameter_id=request.target.parameter_id, code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY, reason=msg))

        return ReasoningResult(
            request_id=req_id,
            scenario_id=request.scenario_id,
            graph_snapshot_id=snapshot.snapshot_id,
            direction="backward",
            status=overall_stat,
            epistemic_status=overall_ep,
            approved_only=request.approved_only,
            fixture_only=snapshot.fixture_only,
            ranking_unit="path",
            ranking_policy_version=RANKING_POLICY_VERSION,
            paths=ranked,
            backward_candidates=candidates,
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


backward_constraint_engine = BackwardConstraintEngine()
