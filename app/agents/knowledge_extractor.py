"""Agent: Knowledge Extraction Agent (Quota-Optimized Dual-Gemini FORGER Extraction)."""

import hashlib
import json
import re
import time
import uuid
from heapq import nlargest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIErrorCategory, AIRequest, AITaskType
from app.core.config import settings
from app.core.logging_config import logger
from app.core.security import sanitize_untrusted_text
from app.extraction.prompts import EXTRACTION_SYSTEM_PROMPT, EXTRACTION_USER_TEMPLATE
from app.models.database import DocumentRecord, ExtractionCacheModel
from app.models.schemas import ControlledPredicate, DocumentExtractionResult, EngineeringLayer, EvidenceCategory
from app.validation.automatic_knowledge import is_access_challenge

EXTRACTION_SCHEMA_VERSION = "v2.3"
EXTRACTION_PROMPT_VERSION = "v2.11"


class CompactProperty(BaseModel):
    property_name: str
    value: str
    unit: str
    evidence_passage: str


class CompactEntity(BaseModel):
    name: str
    layer: EngineeringLayer
    description: str
    evidence_passage: str
    properties: list[CompactProperty] = Field(default_factory=list, max_length=6)


class CompactRelationship(BaseModel):
    source_entity: str
    target_entity: str
    predicate: ControlledPredicate
    explanation: str
    evidence_passage: str


class CompactVariable(BaseModel):
    symbol: str
    definition: str
    unit: str


class CompactModel(BaseModel):
    model_name: str
    entity_name: str
    equation: str
    variables: list[CompactVariable] = Field(max_length=8)
    assumptions: str
    validity_range: str
    evidence_passage: str


class CompactDocumentExtractionResult(BaseModel):
    entities: List[CompactEntity] = Field(max_length=10)
    relationships: List[CompactRelationship] = Field(max_length=10)
    mathematical_models: List[CompactModel] = Field(max_length=4)


EXTRACTION_FALLBACK_ERRORS = {
    AIErrorCategory.RATE_LIMITED, AIErrorCategory.QUOTA_EXHAUSTED, AIErrorCategory.CIRCUIT_OPEN,
    AIErrorCategory.TIMEOUT, AIErrorCategory.NETWORK_ERROR, AIErrorCategory.NOT_CONFIGURED,
    AIErrorCategory.LIVE_DISABLED, AIErrorCategory.PROVIDER_DISABLED, AIErrorCategory.AUTH_ERROR,
    AIErrorCategory.MODEL_UNAVAILABLE, AIErrorCategory.INVALID_RESPONSE,
    AIErrorCategory.SCHEMA_VALIDATION_ERROR, AIErrorCategory.REQUEST_TOO_LARGE,
    AIErrorCategory.UNKNOWN,
}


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

    def _load_document_text(self, doc: DocumentRecord) -> Tuple[str, str]:
        if doc.full_text_path and Path(doc.full_text_path).exists():
            try:
                return Path(doc.full_text_path).read_text(encoding="utf-8", errors="ignore"), "full_text"
            except Exception:
                pass
        if doc.extracted_text_preview:
            return doc.extracted_text_preview, "metadata_only"
        return doc.title, "title_only"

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
        research_query: str | None = None,
    ) -> Tuple[Optional[DocumentExtractionResult], Dict[str, Any]]:
        """
        Run bounded, quota-optimized, chunk-resumable structured extraction on a document using FORGER workload.
        - Checks persistent ExtractionCacheModel before calling AI.
        - Automatically shrinks chunk size on REQUEST_TOO_LARGE instead of looping indefinitely.
        - Persists chunk-level progress on DEFERRED_QUOTA so completed chunks are never restarted.
        """
        gw = gateway or ai_gateway
        target_provider = (provider or settings.BACKGROUND_AGENT_PROVIDER or "ollama").strip().lower()
        if not settings.OLLAMA_ENABLED and target_provider == "ollama":
            target_provider = "groq"
        default_model = {
            "ollama": settings.OLLAMA_PRIMARY_MODEL,
            "groq": settings.GROQ_LIGHT_MODEL,
        }.get(target_provider, settings.GEMINI_FORGER_MODEL)
        target_model = model or default_model
        candidates = [(target_provider, target_model)]
        if target_provider == "groq" and settings.OLLAMA_ENABLED:
            candidates.append(("ollama", settings.OLLAMA_PRIMARY_MODEL))
        if settings.OLLAMA_ENABLED and target_provider in {"groq", "ollama"}:
            light = ("ollama", settings.OLLAMA_LIGHT_MODEL)
            if light[1] and light not in candidates:
                candidates.append(light)

        full_text, source_scope = self._load_document_text(doc)
        if is_access_challenge(full_text):
            return None, {"status": "SOURCE_UNAVAILABLE", "error_category": "ACCESS_CHALLENGE",
                "error_message": "The source returned a browser verification page instead of the engineering document.",
                "provider": target_provider, "model": target_model, "source_scope": "unavailable"}
        compact = target_provider in {"groq", "ollama"}
        chunk_limit = 3800 if target_provider == "groq" else (2800 if target_provider == "ollama" else 12000)
        chunks = chunk_document_text(full_text, max_chunk_chars=chunk_limit, max_chunks=4)
        if source_scope == "full_text":
            terms = set(re.findall(r"\b[a-z0-9]{4,}\b", (research_query or doc.title or "").casefold()))
            available = chunk_document_text(full_text, max_chunk_chars=chunk_limit, max_chunks=32)
            chunk_budget = 4 if research_query else 6
            if len(available) > chunk_budget:
                def _score_chunk(item: Tuple[int, Dict[str, Any]]) -> Tuple[int, int]:
                    idx_c, chunk = item
                    txt = chunk["text"]
                    low = txt.casefold()
                    words = set(re.findall(r"\b[a-z0-9]{4,}\b", low))
                    q_hits = len(terms & words)
                    has_abstract = 4 if (idx_c == 0 or "abstract" in low) else 0
                    has_mech = min(8, len(re.findall(
                        r"\b(?:reduces?|increases?|limits?|limitation|constrains?|impairs?|degradation|short-circuit(?:ing)?|enables?|causes?|induces?|drives?|controls?|improves?|depends on|made of|consists of|contains|removal|efficiency|hydraulic|residence|retention|loading rate|surface area|depth|coverage)\b",
                        low,
                    )))
                    has_eq = 2 if re.search(r"\b[A-Za-z][A-Za-z_0-9]*\s*=\s*[^\s=]", txt) else 0
                    if "[Source equation]" in txt:
                        has_eq += 6
                    has_units = min(4, len(re.findall(
                        r"\b\d+(?:\.\d+)?\s*(?:%|v|kv|w|kw|a|ma|hz|khz|mhz|mohm|ev|k/w|w/mk|lm/w|nm|um|degc|c|k|m/day|g/m2|mg/l|days?|years?|cm|mm|m)\b",
                        low,
                    )))
                    affil_penalty = 5 if (low.count("department of") + low.count("university") + low.count("correspondence:") >= 2) else 0
                    return (q_hits * 2 + has_abstract + has_mech + has_eq + has_units - affil_penalty, -low.count("references"))

                selected_indices = {0} if available else set()
                for idx_c, _ in nlargest(chunk_budget, enumerate(available), key=_score_chunk):
                    selected_indices.add(idx_c)
                    if len(selected_indices) >= chunk_budget:
                        break
                chunks = [available[idx] for idx in sorted(selected_indices)]
            else:
                chunks = available
        if not chunks:
            return None, {"status": "SKIPPED_EMPTY", "provider": target_provider, "model": target_model, "source_scope": source_scope}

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
        last_error_category = None
        last_retry_after = None
        chunks_succeeded = len(done_chunks)
        cache_hits = 0
        total_tokens = 0
        requests_made = 0
        last_provider, last_model = target_provider, target_model

        for idx, ch in enumerate(chunks):
            if idx in done_set or idx < start_chunk:
                continue

            focus = " ".join((research_query or "").casefold().split())[:240]
            chunk_hash = hashlib.sha256(f"{content_hash}\n{focus}\n{ch['text']}".encode("utf-8", errors="ignore")).hexdigest()
            cache_keys = [
                compute_extraction_cache_key(
                    chunk_hash, idx, candidate_provider,
                    candidate_model if candidate_provider == target_provider else f"{candidate_model}:research-compact",
                )
                for candidate_provider, candidate_model in candidates
            ]
            cached_payload: Optional[Dict[str, Any]] = None
            if db is not None:
                try:
                    cached_rows = (
                        db.query(ExtractionCacheModel)
                        .filter(ExtractionCacheModel.cache_key.in_(cache_keys))
                        .all()
                    )
                    payloads = {row.cache_key: row.result_json for row in cached_rows if row.result_json}
                    preferred = next((payloads[key] for key in cache_keys if key in payloads), None)
                    if preferred:
                        cached_payload = json.loads(preferred)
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
                if compact:
                    topic_line = f"RESEARCH CONTEXT (DO NOT QUOTE THIS LINE AS EVIDENCE): {sanitize_untrusted_text(research_query, max_chars=240)}\n" if research_query else ""
                    prompt = (
                        f"DOCUMENT TITLE (DO NOT QUOTE AS EVIDENCE): {sanitize_untrusted_text(doc.title, max_chars=300)}\n"
                        f"{topic_line}"
                        f"SOURCE TEXT:\n{chunk_text}\n\n"
                        "Return JSON with up to 10 engineering entities, up to 10 directional relationships, quantitative properties, and equations (if explicitly stated). "
                        "Use empty arrays for missing claims. Keep descriptions concise.\n"
                        "LAYER RULES:\n"
                        "- Layer 1: Product (complete end system/product, e.g. EV Traction Inverter, LED Lighting System, Floating Treatment Wetland (FTW))\n"
                        "- Layer 2: Subsystem (functional subsystem/stage, e.g. Gate Driver Circuit, Thermal Management Subsystem, Root Matrix)\n"
                        "- Layer 3: Component (physical part/device, e.g. SiC MOSFET, Silicon MOSFET, Heat Sink, Plant Roots, Macrophytes, Biofilm)\n"
                        "- Layer 4: Material (raw/engineered material, e.g. Silicon Carbide, Gallium Nitride, Bismuth Telluride, Gravel, PVC)\n"
                        "- Layer 5: Physical/Chemical Principle (phenomenon or physical parameter, e.g. Switching Loss, Hydraulic Residence Time, Root Surface Area, Nitrate Removal, Efficiency)\n"
                        "- Layer 6: Mathematical Model (named equation/formula)\n"
                        "RELATIONSHIP & EVIDENCE RULES:\n"
                        "- Extract only links the passage directly establishes. Prefer design constraints, operating limits, and measured effects relevant to the research context. Return fewer links when the evidence is weak. Keep study conditions with results.\n"
                        "- Allowed predicates ONLY: contains, consists_of, part_of, made_of, fabricated_from, connected_to, drives, controls, influences, produces, enables, emits, absorbs, transmits, conducts, dissipates_heat, converts, depends_on, constrained_by, governed_by, is_modelled_by.\n"
                        "- Map explicitly stated component use in equipment to 'part_of' (component as source) or 'contains' (product/subsystem as source). Use 'depends_on' for an explicit requirement/dependency, 'constrained_by' for an explicit design limit (affected design first, limiting factor second), and 'influences' for a change to a named outcome.\n"
                        "- Preserve the exact outcome and study scope. Never assign a system result to one component or present modeled values as measurements.\n"
                        "- Both source_entity and target_entity of every relationship MUST also appear with the exact same name in the entities list.\n"
                        "- Use is_modelled_by ONLY when target_entity is Layer 6: Mathematical Model. Never use produces between competing products.\n"
                        "- Every evidence_passage MUST be a self-contained exact verbatim sentence copied from SOURCE TEXT ONLY (NEVER copy DOCUMENT TITLE or RESEARCH CONTEXT, and never start with an unresolved pronoun like 'These systems', 'It', or 'They' without the sentence naming both source_entity and target_entity). Do not shorten, paraphrase, or insert '...' if the full sentence fits.\n"
                        "- Include numerical properties only when SOURCE TEXT states an exact number/range and unit for that entity.\n"
                        "- Include mathematical_models only when SOURCE TEXT explicitly states an equation (lhs = rhs) with defined variables and units; omit otherwise. "
                        "Copy explicit arithmetic exactly with its surrounding variable definitions. Include units for every symbol, "
                        "including named physical constants in the equation. Use the name of the actual system from entities as entity_name, "
                        "never a variable symbol. Include only applicability limits stated for this equation. Skip scrambled formulas."
                    )
                req = AIRequest(
                    provider=target_provider,
                    workload="FORGER",
                    model=target_model,
                    agent_role=self.role,
                    job_id=job_id,
                    task_type=AITaskType.EXTRACTION,
                    request_purpose=f"Extract 6-layer knowledge from doc {doc.id[:8]} chunk {idx}",
                    system_prompt=("Extract ONLY source-grounded 6-layer engineering claims. Classify components like SiC MOSFET or LED Chip in Layer 3: Component, materials in Layer 4: Material, and phenomena/metrics like switching loss or efficiency in Layer 5: Physical/Chemical Principle. Ignore authors, affiliations, universities, and generic goals.")
                        if compact else EXTRACTION_SYSTEM_PROMPT,
                    prompt=prompt,
                    response_schema=CompactDocumentExtractionResult if compact else DocumentExtractionResult,
                    temperature=0.1,
                    max_output_tokens=(1350 if shrink_try == 0 else 1600) if compact else (1800 if shrink_try == 0 else 1000),
                )
                cloud_deferred = None
                local_unavailable = None
                for attempt_provider, attempt_model in candidates:
                    attempt_parameters = {
                        "provider": attempt_provider,
                        "model": attempt_model,
                        "request_id": str(uuid.uuid4()),
                    }
                    if attempt_provider == "ollama" and compact and "1.5b" in (attempt_model or "").lower():
                        attempt_parameters["prompt"] = req.prompt + (
                            "\nFor this local run, return at most three relevant entities, two relationships, "
                            "and one directly stated equation. Prioritize an exact source equation when present."
                        )
                        attempt_parameters["max_output_tokens"] = min(req.max_output_tokens or 900, 900)
                    attempt = req.model_copy(update=attempt_parameters)
                    resp = gw.generate_structured(attempt)
                    requests_made += 1
                    total_tokens += sum(n or 0 for n in (
                        resp.actual_input_tokens, resp.actual_output_tokens, resp.reasoning_tokens
                    ))
                    if (
                        attempt_provider == "groq"
                        and resp.error_category == AIErrorCategory.QUOTA_EXHAUSTED
                        and ("TPM cap reached" in (resp.error_message or "") or "RPM cap reached" in (resp.error_message or ""))
                        and (resp.retry_after_seconds or 0) <= 62
                    ):
                        wait_s = min(max((resp.retry_after_seconds or 15.0) + 0.5, 2.0), 45.0)
                        logger.info(f"Pacing Groq extraction {wait_s:.1f}s for 60s window instead of slow CPU Ollama fallback.")
                        time.sleep(wait_s)
                        attempt = req.model_copy(update={
                            "provider": attempt_provider,
                            "model": attempt_model,
                            "request_id": str(uuid.uuid4()),
                        })
                        resp = gw.generate_structured(attempt)
                        requests_made += 1
                        total_tokens += sum(n or 0 for n in (
                            resp.actual_input_tokens, resp.actual_output_tokens, resp.reasoning_tokens
                        ))
                    if resp.error_category not in EXTRACTION_FALLBACK_ERRORS:
                        break
                    if attempt_provider == "groq" and resp.error_category in {
                        AIErrorCategory.RATE_LIMITED, AIErrorCategory.CIRCUIT_OPEN, AIErrorCategory.QUOTA_EXHAUSTED,
                    }:
                        cloud_deferred = resp.model_copy(update={"status": "DEFERRED_QUOTA"})
                    if attempt_provider == "ollama" and resp.error_category in {
                        AIErrorCategory.NETWORK_ERROR, AIErrorCategory.TIMEOUT, AIErrorCategory.CIRCUIT_OPEN,
                    }:
                        local_unavailable = resp
                if cloud_deferred and resp.status not in {"OK", "CANCELLED"}:
                    if local_unavailable:
                        resp = local_unavailable.model_copy(update={
                            "status": "DEFERRED_QUOTA",
                            "retry_after_seconds": 120,
                            "error_message": "Cloud extraction is temporarily limited and local Ollama is unavailable. The worker will retry automatically.",
                        })
                    elif resp.status != "DEFERRED_QUOTA":
                        resp = cloud_deferred
                last_provider, last_model = resp.provider, resp.model
                last_status = resp.status
                last_error = resp.error_message
                last_error_category = resp.error_category.value if resp.error_category else None
                last_retry_after = resp.retry_after_seconds

                if resp.error_category in {
                    AIErrorCategory.REQUEST_TOO_LARGE, AIErrorCategory.INVALID_RESPONSE,
                    AIErrorCategory.SCHEMA_VALIDATION_ERROR,
                } and shrink_try == 0:
                    chunk_text = chunk_text[: max(1200, len(chunk_text) // 2)]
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

            try:
                if compact:
                    claims = CompactDocumentExtractionResult.model_validate(resp.parsed_json)
                    models = [{
                        **model.model_dump(exclude={"variables"}), "notation": "Plain",
                        "variables": {variable.symbol: variable.definition for variable in model.variables},
                        "units": {variable.symbol: variable.unit for variable in model.variables},
                    } for model in claims.mathematical_models]
                    category = EvidenceCategory.PATENT_CLAIM if doc.source_category == "category2_patents" else EvidenceCategory.LITERATURE_REPORTED_RESULT
                    part = DocumentExtractionResult(document_title=doc.title, summary_of_findings="", evidence_category=category,
                        **claims.model_dump(exclude={"mathematical_models"}), mathematical_models=models)
                else:
                    part = DocumentExtractionResult.model_validate(resp.parsed_json)
            except ValidationError:
                last_status = "ERROR"
                last_error = "The model returned an invalid extraction payload."
                continue
            serialized = part.model_dump(mode="json")
            merged.entities.extend(part.entities)
            merged.relationships.extend(part.relationships)
            merged.mathematical_models.extend(part.mathematical_models)
            merged.evidence_category = part.evidence_category
            if part.summary_of_findings:
                summaries.append(part.summary_of_findings)

            done_set.add(idx)
            done_chunks = sorted(done_set)
            partial_list.append(serialized)
            chunks_succeeded += 1

            if db is not None:
                # This fallback uses the compact schema and chunking even for the primary local model.
                cache_model = resp.model if resp.provider == target_provider else f"{resp.model}:research-compact"
                cache_key = compute_extraction_cache_key(chunk_hash, idx, resp.provider, cache_model)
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
                                provider=resp.provider,
                                model=resp.model,
                                result_json=json.dumps(serialized),
                                tokens_used=(resp.actual_input_tokens or 0) + (resp.actual_output_tokens or 0),
                            )
                        )
                        db.commit()
                except Exception:
                    db.rollback()

        if chunks_succeeded == 0:
            return None, {
                "status": last_status,
                "error_category": last_error_category,
                "error_message": last_error,
                "retry_after_seconds": last_retry_after,
                "provider": last_provider,
                "model": last_model,
                "source_scope": source_scope,
            }

        merged.summary_of_findings = " ".join(summaries)[:1500]
        return merged, {
            "status": "OK",
            "provider": last_provider,
            "workload": "FORGER",
            "model": last_model,
            "source_scope": source_scope,
            "chunks_processed": chunks_succeeded,
            "total_chunks": len(chunks),
            "cache_hits": cache_hits,
            "requests_used": requests_made,
            "tokens_used": total_tokens,
            "extraction_method": f"AI_{last_provider.upper()}_FORGER",
            "source_text": full_text,
        }


knowledge_extraction_agent = KnowledgeExtractionAgent()
