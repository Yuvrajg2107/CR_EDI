"""Recheck saved source passages without collecting or inventing new data."""

import argparse
from collections import Counter
import json

from sqlalchemy import select

from app.agents.db_integrator import database_integration_agent
from app.agents.knowledge_extractor import knowledge_extraction_agent
from app.database.session import SessionLocal
from app.models.database import DocumentRecord, EvidenceRecordModel, ProcessingJobModel
from app.reasoning.repository_adapter import count_scientific_coverage
from app.validation.automatic_knowledge import evaluate_document_candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Persist rule-verified decisions. Default is a dry run.")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--all", action="store_true", help="Re-evaluate all extracted documents with non-heuristic evidence.")
    parser.add_argument("--job", help="Restrict re-evaluation to sources collected by this research job.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 5000:
        parser.error("--limit must be between 1 and 5000")
    total = Counter()
    with SessionLocal() as db:
        before_cov = count_scientific_coverage(db)
        if args.all:
            evidence = select(EvidenceRecordModel.document_id).where(
                EvidenceRecordModel.is_heuristic_generated.is_not(True),
                EvidenceRecordModel.document_id.is_not(None),
            )
        else:
            evidence = select(EvidenceRecordModel.document_id).where(
                EvidenceRecordModel.validation_status.in_(("VERIFIED_PASSAGE", "VERIFIED", "NEEDS_REVIEW")),
                EvidenceRecordModel.human_review_status.in_(("PENDING", "NEEDS_REVIEW", "INSUFFICIENT_EVIDENCE")),
                EvidenceRecordModel.is_heuristic_generated.is_not(True),
                EvidenceRecordModel.document_id.is_not(None),
            )
        query = db.query(DocumentRecord).filter(DocumentRecord.id.in_(evidence))
        if args.job:
            job = db.get(ProcessingJobModel, args.job)
            if not job:
                parser.error("Research job was not found.")
            source_ids = json.loads(job.checkpoint_json or "{}").get("collected_doc_ids", [])
            query = query.filter(DocumentRecord.id.in_(source_ids))
        documents = query.order_by(
            DocumentRecord.created_at.desc(), DocumentRecord.id,
        ).limit(args.limit).all()
        print(f"Found {len(documents)} candidate document(s) to check.", flush=True)
        for idx, doc in enumerate(documents, start=1):
            source_text, _ = knowledge_extraction_agent._load_document_text(doc)
            total.update(evaluate_document_candidates(db, doc, source_text, close_candidates=True))
            if idx % 10 == 0 or idx == len(documents):
                print(f"Progress: {idx}/{len(documents)} docs -> {dict(total)}", flush=True)
        if args.apply:
            sync_counts = database_integration_agent.sync_approved_to_graph(db)
            db.commit()
        else:
            sync_counts = {}
            db.rollback()
        after_cov = count_scientific_coverage(db)
    print(json.dumps({
        "applied": args.apply,
        "documents_checked": len(documents),
        **total,
        "sync": sync_counts,
        "coverage_before": before_cov,
        "coverage_after": after_cov,
    }))


if __name__ == "__main__":
    main()
