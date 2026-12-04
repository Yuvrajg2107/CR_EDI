"""Phase 13: Evidence-Preserving Customized Engineering & Innovation Report Generator."""

import html
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import safe_file_path
from app.innovation.opportunity_engine import innovation_engine
from app.models.database import (
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedRelationshipModel,
    InnovationReportModel,
    KnowledgeGapModel,
    MathematicalModelModel,
    utcnow,
)
from app.reasoning.backward_constraint import backward_constraint_engine
from app.reasoning.forward_impact import forward_impact_engine
from app.storage.archive_manager import archive_manager


SUPPORTED_REPORT_TYPES = {
    "product_analysis",
    "technology_impact",
    "backward_constraints",
    "component_alternatives",
    "material_comparisons",
    "knowledge_gaps",
    "research_findings",
    "innovation_opportunities",
}


class InnovationReportGenerator:
    """Builds 11-section evidence-grounded engineering reports saved for offline replay & HTML export."""

    def __init__(self, report_dir: Optional[str] = None):
        self.report_dir = Path(report_dir or settings.REPORT_STORAGE_PATH)
        self.report_dir.mkdir(parents=True, exist_ok=True)

    def generate_report(
        self,
        report_type: str,
        user_objective: str,
        db: Session,
        target_entity: Optional[str] = None,
        limitation_or_change: Optional[str] = None,
    ) -> Dict[str, Any]:
        rtype = report_type if report_type in SUPPORTED_REPORT_TYPES else "innovation_opportunities"

        approved_entities = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "APPROVED").all()
        approved_rels = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.review_status == "APPROVED").all()
        approved_models = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status == "APPROVED").all()
        non_heuristic_ev = (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.is_heuristic_generated == False)
            .limit(20)
            .all()
        )
        open_gaps = db.query(KnowledgeGapModel).filter(KnowledgeGapModel.status.in_(["OPEN", "PLANNED"])).limit(10).all()
        docs = db.query(DocumentRecord).order_by(DocumentRecord.created_at.desc()).limit(15).all()

        # Reasoning paths
        reasoning_paths: Dict[str, Any] = {}
        if target_entity:
            if rtype in ("technology_impact", "material_comparisons"):
                reasoning_paths["forward_impact"] = forward_impact_engine.analyze_impact(
                    target_entity,
                    limitation_or_change or "Property or material enhancement",
                    db=db,
                ).model_dump()
            if rtype in ("backward_constraints", "product_analysis"):
                reasoning_paths["backward_constraints"] = backward_constraint_engine.analyze_bottleneck(
                    target_entity,
                    limitation_or_change or "System performance bottleneck",
                    db=db,
                ).model_dump()

        opps = [o.to_dict() for o in innovation_engine.discover_opportunities(domain_filter=target_entity, db=db)]

        # Group six layers
        layers: Dict[str, List[Dict[str, str]]] = {}
        for e in approved_entities:
            layers.setdefault(e.layer, []).append({"name": e.name, "category": e.category or "", "description": e.description or ""})

        report_id = str(uuid.uuid4())
        title = f"{rtype.replace('_', ' ').title()}: {target_entity or user_objective[:60]}"
        snapshot_summary = (
            f"Approved Entities={len(approved_entities)}, Relationships={len(approved_rels)}, "
            f"Models={len(approved_models)}, Documents={db.query(DocumentRecord).count()}"
        )

        payload = {
            "id": report_id,
            "report_type": rtype,
            "title": title,
            "generated_at": utcnow().isoformat(),
            "provider": "deterministic_reasoning_engine",
            "model": "six_layer_evidence_v2",
            "db_snapshot_summary": snapshot_summary,
            "sections": {
                "1_user_objective": user_objective,
                "2_engineering_context": f"Six-layer engineering analysis focused on '{target_entity or 'Platform Knowledge Base'}'.",
                "3_six_layer_knowledge": layers,
                "4_source_evidence": [
                    {
                        "source_title": ev.source_title,
                        "url": ev.original_url,
                        "passage": ev.supporting_passage,
                        "category": ev.evidence_category,
                        "validation_status": ev.validation_status,
                    }
                    for ev in non_heuristic_ev
                ],
                "5_reasoning_paths": reasoning_paths,
                "6_supported_calculations": [
                    {"model": m.model_name, "equation": m.equation, "assumptions": m.assumptions}
                    for m in approved_models
                ],
                "7_constraints_and_assumptions": [
                    m.assumptions for m in approved_models if m.assumptions
                ] or ["All conclusions are restricted to human-approved records in the six-layer database."],
                "8_engineering_opportunities_hypotheses": opps,
                "9_limitations": [
                    "Records awaiting human review are excluded from approved reasoning paths.",
                    "Innovation opportunities are explicitly labelled hypotheses until experimentally verified.",
                ],
                "10_recommended_further_research": [
                    {"gap_type": g.gap_type, "entity": g.associated_entity, "objective": g.research_objective}
                    for g in open_gaps
                ],
                "11_references": [
                    {"title": d.title, "source": d.source_name, "url": d.url, "year": d.year}
                    for d in docs
                ],
            },
        }

        md = self._render_markdown(payload)
        html_doc = self._render_html(payload)
        html_file = safe_file_path(str(self.report_dir), f"report_{report_id[:12]}.html")
        html_file.write_text(html_doc, encoding="utf-8")

        archive_manager.archive_file(
            local_file=html_file,
            subdir="08_Innovation_Reports",
            artifact_type="INNOVATION_REPORT",
            db=db,
            target_filename=html_file.name,
        )

        row = InnovationReportModel(
            id=report_id,
            report_type=rtype,
            title=title[:400],
            user_objective=user_objective,
            content_json=json.dumps(payload),
            markdown_content=md,
            html_path=str(html_file),
            provider=payload["provider"],
            model=payload["model"],
            db_snapshot_summary=snapshot_summary,
            is_replay_saved=True,
        )
        db.add(row)
        db.commit()
        return {**payload, "markdown": md, "html_path": str(html_file)}

    @staticmethod
    def _render_markdown(payload: Dict[str, Any]) -> str:
        s = payload["sections"]
        lines = [
            f"# {payload['title']}",
            f"**Report Type:** `{payload['report_type']}` | **Generated:** `{payload['generated_at']}` | **Snapshot:** `{payload['db_snapshot_summary']}`",
            "",
            "## 1. User Objective",
            s["1_user_objective"],
            "",
            "## 2. Engineering Context",
            s["2_engineering_context"],
            "",
            "## 3. Relevant Six-Layer Knowledge (Human-Approved)",
        ]
        for layer, items in s["3_six_layer_knowledge"].items():
            lines.append(f"### {layer}")
            for it in items:
                lines.append(f"- **{it['name']}** ({it['category']}): {it['description']}")
        lines.extend([
            "",
            "## 4. Source Evidence",
            f"Non-heuristic verified evidence passages included: {len(s['4_source_evidence'])}",
            "",
            "## 5. Reasoning Paths",
            "```json\n" + json.dumps(s["5_reasoning_paths"], indent=2) + "\n```",
            "",
            "## 6. Supported Mathematical Models & Calculations",
        ])
        for m in s["6_supported_calculations"]:
            lines.append(f"- **{m['model']}**: `{m['equation']}` (Assumptions: {m['assumptions']})")
        lines.extend(["", "## 7. Constraints and Assumptions"])
        for c in s["7_constraints_and_assumptions"]:
            lines.append(f"- {c}")
        lines.extend(["", "## 8. Potential Engineering Opportunities (Hypotheses Requiring Verification)"])
        for op in s["8_engineering_opportunities_hypotheses"]:
            lines.append(f"- **{op['title']}** [{op.get('hypothesis_status', 'HYPOTHESIS')}]: {op['candidate_intervention']}")
        lines.extend(["", "## 9. Limitations"])
        for l in s["9_limitations"]:
            lines.append(f"- {l}")
        lines.extend(["", "## 10. Recommended Further Research"])
        for g in s["10_recommended_further_research"]:
            lines.append(f"- **{g['entity']}** ({g['gap_type']}): {g['objective']}")
        lines.extend(["", "## 11. References"])
        for r in s["11_references"]:
            lines.append(f"- {r['title']} ({r['source']}, {r.get('year') or 'n.d.'}) — {r.get('url') or 'Local record'}")
        return "\n".join(lines)

    @staticmethod
    def _render_html(payload: Dict[str, Any]) -> str:
        s = payload["sections"]
        title_esc = html.escape(payload["title"])
        body_json = html.escape(json.dumps(s, indent=2))
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{title_esc}</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; max-width: 960px; margin: 2rem auto; color: #0f172a; line-height: 1.5; }}
    h1, h2 {{ color: #1e293b; border-bottom: 1px solid #cbd5e1; padding-bottom: 0.3rem; }}
    .meta {{ background: #f1f5f9; padding: 0.75rem 1rem; border-radius: 6px; font-size: 0.9rem; }}
    .badge {{ display: inline-block; background: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 4px; font-size: 0.8rem; font-weight: 600; }}
    pre {{ background: #0f172a; color: #e2e8f0; padding: 1rem; border-radius: 6px; overflow-x: auto; font-size: 0.85rem; }}
    @media print {{ body {{ margin: 0.5in; }} }}
  </style>
</head>
<body>
  <h1>{title_esc}</h1>
  <div class="meta">
    <strong>Report Type:</strong> {html.escape(payload['report_type'])} |
    <strong>Generated:</strong> {html.escape(payload['generated_at'])} |
    <strong>Snapshot:</strong> {html.escape(payload['db_snapshot_summary'])}
  </div>
  <h2>1. User Objective</h2>
  <p>{html.escape(s['1_user_objective'])}</p>
  <h2>2. Engineering Context</h2>
  <p>{html.escape(s['2_engineering_context'])}</p>
  <h2>3. Structured Report Data (Approved Facts vs Hypotheses)</h2>
  <p><span class="badge">NOTE</span> Unverified candidates are excluded; innovation opportunities are hypotheses pending verification.</p>
  <pre>{body_json}</pre>
</body>
</html>"""

    def list_reports(self, db: Session, limit: int = 20) -> List[Dict[str, Any]]:
        rows = db.query(InnovationReportModel).order_by(InnovationReportModel.created_at.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "report_type": r.report_type,
                "title": r.title,
                "user_objective": r.user_objective,
                "provider": r.provider,
                "model": r.model,
                "db_snapshot_summary": r.db_snapshot_summary,
                "html_path": r.html_path,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


report_generator = InnovationReportGenerator()

