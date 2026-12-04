"""Agent: Knowledge Extraction Agent (Quota-Optimized Dual-Gemini FORGER Extraction)."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIErrorCategory, AIRequest, AITaskType
from app.core.config import settings
from app.core.logging_config import logger
from app.core.security import sanitize_untrusted_text
from app.extraction.prompts import EXTRACTION_SYSTEM_PROMPT, EXTRACTION_USER_TEMPLATE
from app.models.database import DocumentRecord, ExtractionCacheModel
from app.models.schemas import DocumentExtractionResult

EXTRACTION_SCHEMA_VERSION = "v2.0"
EXTRACTION_PROMPT_VERSION = "v2.0"


def compute_extraction_cache_key(
    content_hash: str,
    chunk_index: int,
    provider: str,
    model: str,
) -> str:
    raw = f"{content_hash}|{chunk_index}|{EXTRACTION_SCHEMA_VERSION}|{EXTRACTION_PROMPT_VERSION}|{provider}|{model}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def chunk_document_text(
    text: str,
    max_chunk_chars: int = 12000,
    overlap_chars: int = 300,
    max_chunks: int = 2,
) -> List[Dict[str, Any]]:
    """
    Split document text into bounded semantic chunks preserving PAGE markers.
    Optimized for a 16-RPD Gemini Forger budget: extracts maximum value per structured call
    without blindly sending oversized full documents.
    """
    if not text:
        return []
    cleaned = sanitize_untrusted_text(text, max_chars=40000)
    page_blocks = re.split(r"(?=--- PAGE \d+ ---)", cleaned)
    chunks: List[Dict[str, Any]] = []
    buf = ""
    current_page: Optional[int] = None

    for block in page_blocks:
        m = re.match(r"--- PAGE (\d+) ---", block.strip())
        if m:
            current_page = int(m.group(1))
        if len(buf) + len(block) <= max_chunk_chars:
            buf += ("\n" if buf else "") + block
        else:
            if buf.strip():
                chunks.append({"text": buf.strip(), "page_number": current_page})
            start = 0
            while start < len(block):
                end = min(len(block), start + max_chunk_chars)
                piece = block[start:end].strip()
                if piece:
                    chunks.append({"text": piece, "page_number": current_page})
                if end >= len(block):
                    break
                start = max(0, end - overlap_chars)
            buf = ""
    if buf.strip():
        chunks.append({"text": buf.strip(), "page_number": current_page})
    return chunks[:max_chunks]


class KnowledgeExtractionAgent:
    """Extracts structured Six-Layer knowledge candidates using the dedicated Gemini FORGER client."""

    role = "knowledge_extraction_agent"

    def _load_document_text(self, doc: DocumentRecord) -> str:
        if doc.full_text_path and Path(doc.full_text_path).exists():
            try:
                return Path(doc.full_text_path).read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass
        return doc.extracted_text_preview or doc.title

    def extract_for_document(
        self,
        doc: DocumentRecord,
        gateway=None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        job_id: Optional[str] = None,
        start_chunk: int = 0,
        completed_chunks: Optional[List[int]] = None,
        partial_results: Optional[List[Dict[str, Any]]] = None,
        db: Optional[Session] = None,
    ) -> Tuple[Optional[DocumentExtractionResult], Dict[str, Any]]:
        """
        Run bounded, quota-optimized, chunk-resumable structured extraction on a document using FORGER workload.
        - Checks persistent ExtractionCacheModel before calling AI.
        - Automatically shrinks chunk size on REQUEST_TOO_LARGE instead of looping indefinitely.
        - Persists chunk-level progress on DEFERRED_QUOTA so completed chunks are never restarted.
        """
        gw = gateway or ai_gateway
        target_provider = (provider or settings.BACKGROUND_AGENT_PROVIDER or "ollama").strip().lower()
        default_model = settings.OLLAMA_PRIMARY_MODEL if target_provider == "ollama" else settings.GEMINI_FORGER_MODEL
        target_model = model or default_model

        full_text = self._load_document_text(doc)
        chunk_limit = 6000 if target_provider == "ollama" else 12000
        chunks = chunk_document_text(full_text, max_chunk_chars=chunk_limit, max_chunks=2)
        if not chunks:
            return None, {"status": "SKIPPED_EMPTY", "provider": target_provider, "model": target_model}

        content_hash = doc.checksum or hashlib.sha256(full_text.encode("utf-8", errors="ignore")).hexdigest()
        done_chunks: List[int] = sorted(set(completed_chunks or []))
        done_set = set(done_chunks)
        partial_list: List[Dict[str, Any]] = list(partial_results or [])

        merged = DocumentExtractionResult(
            document_title=doc.title,
            entities=[],
            relationships=[],
            mathematical_models=[],
            summary_of_findings="",
        )
        summaries: List[str] = []
        for p_dict in partial_list:
            try:
                part = DocumentExtractionResult(**p_dict)
                merged.entities.extend(part.entities)
                merged.relationships.extend(part.relationships)
                merged.mathematical_models.extend(part.mathematical_models)
                merged.evidence_category = part.evidence_category
                if part.summary_of_findings:
                    summaries.append(part.summary_of_findings)
            except Exception:
                pass

        last_status = "OK"
        last_error = None
        last_retry_after = None
        chunks_succeeded = len(done_chunks)
        cache_hits = 0
        total_tokens = 0
        requests_made = 0

        for idx, ch in enumerate(chunks):
            if idx in done_set or idx < start_chunk:
                continue

            cache_key = compute_extraction_cache_key(content_hash, idx, target_provider, target_model)
            cached_payload: Optional[Dict[str, Any]] = None
            if db is not None:
                try:
                    cached_row = (
                        db.query(ExtractionCacheModel)
                        .filter(ExtractionCacheModel.cache_key == cache_key)
                        .first()
                    )
                    if cached_row and cached_row.result_json:
                        cached_payload = json.loads(cached_row.result_json)
                except Exception:
                    cached_payload = None

            if cached_payload is not None:
                part = DocumentExtractionResult(**cached_payload)
                merged.entities.extend(part.entities)
                merged.relationships.extend(part.relationships)
                merged.mathematical_models.extend(part.mathematical_models)
                merged.evidence_category = part.evidence_category
                if part.summary_of_findings:
                    summaries.append(part.summary_of_findings)
                done_set.add(idx)
                done_chunks = sorted(done_set)
                partial_list.append(cached_payload)
                chunks_succeeded += 1
                cache_hits += 1
                continue

            chunk_text = ch["text"]
            resp = None
            for shrink_try in range(2):
                prompt = EXTRACTION_USER_TEMPLATE.format(
                    title=sanitize_untrusted_text(doc.title, max_chars=400),
                    category=doc.source_category,
                    content=chunk_text,
                )
                req = AIRequest(
                    provider=target_provider,
                    workload="FORGER",
                    model=target_model,
                    agent_role=self.role,
                    job_id=job_id,
                    task_type=AITaskType.EXTRACTION,
                    request_purpose=f"Extract 6-layer knowledge from doc {doc.id[:8]} chunk {idx}",
                    system_prompt=EXTRACTION_SYSTEM_PROMPT,
                    prompt=prompt,
                    response_schema=DocumentExtractionResult,
                    temperature=0.1,
                    max_output_tokens=1800 if shrink_try == 0 else 1000,
                )
                resp = gw.generate_structured(req)
                requests_made += 1
                total_tokens += (resp.actual_input_tokens or 0) + (resp.actual_output_tokens or 0)
                last_status = resp.status
                last_error = resp.error_message
                last_retry_after = resp.retry_after_seconds

                if resp.error_category == AIErrorCategory.REQUEST_TOO_LARGE and shrink_try == 0:
                    chunk_text = chunk_text[: max(2000, len(chunk_text) // 3)]
                    continue
                break

            if not resp or resp.status != "OK" or not resp.parsed_json:
                if resp and resp.status in {"BLOCKED_CONFIG", "DEFERRED_QUOTA"}:
                    pending_chunks = [i for i in range(len(chunks)) if i not in done_set]
                    return None, {
                        "status": resp.status,
                        "error_category": resp.error_category.value,
                        "error_message": resp.error_message,
                        "retry_after_seconds": resp.retry_after_seconds,
                        "provider": resp.provider,
                        "workload": resp.workload,
                        "model": resp.model,
                        "current_chunk": idx,
                        "total_chunks": len(chunks),
                        "completed_chunks": done_chunks,
                        "pending_chunks": pending_chunks,
                        "partial_results": partial_list,
                        "quota_restriction_type": resp.error_category.value,
                    }
                continue

            part = DocumentExtractionResult(**resp.parsed_json)
            merged.entities.extend(part.entities)
            merged.relationships.extend(part.relationships)
            merged.mathematical_models.extend(part.mathematical_models)
            merged.evidence_category = part.evidence_category
            if part.summary_of_findings:
                summaries.append(part.summary_of_findings)

            done_set.add(idx)
            done_chunks = sorted(done_set)
            partial_list.append(resp.parsed_json)
            chunks_succeeded += 1

            if db is not None:
                try:
                    existing_c = (
                        db.query(ExtractionCacheModel)
                        .filter(ExtractionCacheModel.cache_key == cache_key)
                        .first()
                    )
                    if not existing_c:
                        db.add(
                            ExtractionCacheModel(
                                cache_key=cache_key,
                                document_id=doc.id,
                                content_sha256=content_hash,
                                chunk_index=idx,
                                schema_version=EXTRACTION_SCHEMA_VERSION,
                                prompt_version=EXTRACTION_PROMPT_VERSION,
                                provider=target_provider,
                                model=target_model,
                                result_json=json.dumps(resp.parsed_json),
                                tokens_used=(resp.actual_input_tokens or 0) + (resp.actual_output_tokens or 0),
                            )
                        )
                        db.commit()
                except Exception:
                    db.rollback()

        if chunks_succeeded == 0:
            return None, {
                "status": last_status,
                "error_message": last_error,
                "retry_after_seconds": last_retry_after,
                "provider": target_provider,
                "model": target_model,
            }

        merged.summary_of_findings = " ".join(summaries)[:1500]
        return merged, {
            "status": "OK",
            "provider": target_provider,
            "workload": "FORGER",
            "model": target_model,
            "chunks_processed": chunks_succeeded,
            "total_chunks": len(chunks),
            "cache_hits": cache_hits,
            "requests_used": requests_made,
            "tokens_used": total_tokens,
            "extraction_method": f"AI_{target_provider.upper()}_FORGER",
            "source_text": full_text,
        }


knowledge_extraction_agent = KnowledgeExtractionAgent()
