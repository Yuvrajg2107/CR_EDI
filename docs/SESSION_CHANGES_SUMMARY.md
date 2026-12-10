# Session Changes Summary

**Branch:** `feat/supabase-migration` (uncommitted working tree on top of `f9d4adf`)  
**Date:** 2026-12-10

---

## 1. Root-Cause Diagnosis

1. **Over-strict automatic validation & query-time re-filtering**:
   - `_valid_entity` previously relied on a small hardcoded `LAYER_TERMS` whitelist, dropping domain terms such as `Biofilm`, `Gravel`, `Sand`, `Floating Structure`, `Root Zone`, `Submergence Depth Ratio (SDR)`, `Weir Height`, and `Nitrate Removal`.
   - `relationship_passage_supports` in `app/validation/automatic_knowledge.py` rejected valid scientific sentences containing decimals inside clauses (`0.6`, `2.5%`), parenthetical acronyms in the middle of entity names (`Floating Treatment Wetland (FTW) System`, `Total nitrogen (TN) removal`), chemical formula notation differences (`NO 3 -N` vs `nitrate`), active-voice `constrained_by`/`depends_on` clauses, compound structural phrases (`FTW root zone`), and `is_modelled_by` statements shadowed by an earlier branch.
   - `load_db_snapshot(..., scientific_only=True)` in `app/reasoning/repository_adapter.py` re-ran `relationship_passage_supports`, hiding even `APPROVED` edges.
2. **Unicode, unit, and model-linking drops**:
   - `extractors.py` and `evidence_validator.py` lacked NFKC normalization (`ﬁ` ligatures, narrow spaces, smart quotes, JATS XML tags, `[cite]` markers, `...` ellipses), and `VALID_UNITS` / property validation rejected hydraulic/scientific units (`L/m2day`, `m/day`, `g/m2/day`, `mΩ·cm²`, `Ω·cm`, `at/cm^3`, `$/acre`), scientific notation (`2×10^17`), `$` ranges, and values ending in `%`.
   - `db_integrator.py` resolved model entities with `approved_only=True` before entities were promoted and failed on multi-layer name matches.
3. **Database connection drops & N+1 queries**:
   - `session.py` lacked psycopg TCP keepalives, while `workers.py` held sessions open across AI extraction calls.
   - `evaluate_document_candidates` (`automatic_knowledge.py`) and `get_job_candidates_trace` (`routes.py`) issued hundreds of per-row queries against remote Supabase PostgreSQL.
4. **Incomplete innovation tracing & UI gaps**:
   - `app/innovation/analysis.py` traced only a single entity ID, ignored equivalent aliases (`Floating Treatment Wetland`, `(FTW)`, `(FTW) System`), excluded structural/model-binding links and approved entity-level design findings, duplicated measurements in `_reported_values`, and failed `application_supported` scope checks on leading articles and plurals (`"in a stormwater retention pond"`).

---

## 2. Files Modified

### Document Processing & Evidence Validation
- **`app/document_processing/extractors.py`**: Added `unicodedata` NFKC normalization and invisible/soft-hyphen cleanup (`\u00ad`, `\u200b`) in `extract_from_pdf` and `extract_from_html`.
- **`app/validation/evidence_validator.py`**:
  - Added NFKC, XML-tag, dash, smart-quote, `[cite]`-stripping, compact alphanumeric, and localized ellipsis matching in `_normalize_ws`, `_compact_alnum`, and `passage_matches_source`.
  - Expanded `VALID_UNITS` with hydraulic, areal, concentration, cost, and resistivity units (`L/m2day`, `L/m^2/day`, `m/day`, `g/m2/day`, `at/cm^3`, `atoms/cm^3`, `mOhm*cm^2`, `Ω·cm`, `mΩ·cm²`, `per acre`, `USD/acre`).
  - Guarded `is_reviewable_source_evidence` against bot-check interstitials.
- **`app/validation/automatic_knowledge.py`**:
  - Replaced the hardcoded `LAYER_TERMS` whitelist with normalized entity/passage checks (`_clean_text`, `_endpoint_forms`, `_name_in_passage`, `_valid_entity`) while blocking noise/affiliation/bot-check pages.
  - Updated `relationship_passage_supports` with decimal-safe bounded clause gaps `(?:[^.!?;]|\.(?=\d)){0,180}`, middle-of-name `(ABBR)` extraction, `NO3-N` / `nitrate` action-object matching, active-voice `constrained_by`/`depends_on`, root-context-guarded `surface area`, compound `contains`/`part_of` (`"FTW root zone"`), and `is_modelled_by` `"developed/fitted ... based on"` support.
  - Allowed `made_of`/`fabricated_from` targets in `Layer 3: Component` or `Layer 4: Material`; lowered short abstract threshold to 40 chars; expanded `_valid_property_value` (`×`, `$`, ranges) and unit matching; added unattached model entity linking; preserved `VERIFIED_PASSAGE` when local temp files were cleaned up; and batch-preloaded all entities/relationships/properties/models/conflicts in `evaluate_document_candidates`.

### Extraction, Integration, Database & API
- **`app/agents/knowledge_extractor.py`**:
  - Bumped `EXTRACTION_PROMPT_VERSION` to `"v2.10"`, increased compact `chunk_limit` (Groq `3800` / Ollama `2800`) and full-text chunk selection to `max_chunks=6` with constraint/equation/hydraulic scoring keywords, updated compact prompt limits (`10` entities / `10` relationships) with anti-pronoun and anti-query-leak rules, and restricted the 3-entity cap to Ollama `1.5b` models.
- **`app/agents/db_integrator.py`**:
  - Improved `resolve_entity` (acronym stripping + multi-layer tie-breaking), retained non-heuristic relationship evidence, removed `approved_only=True` during model linking with `entity_map` fallback, and gated `evaluate_document_candidates` on `not settings.REQUIRE_HUMAN_APPROVAL`.
- **`app/database/session.py`**: Added psycopg TCP keepalives (`keepalives=1`, `keepalives_idle=30`, `keepalives_interval=10`, `keepalives_count=5`) and `pool_recycle=180`.
- **`app/database/migrations.py`**: Narrowed startup status normalization from `IN ('WITHHELD', 'PENDING', 'NEEDS_REVIEW')` to `IN ('WITHHELD')`.
- **`app/jobs/workers.py`**: Normalized `extracted_text_preview`, added `db.commit()` before AI extraction, and added `OperationalError` retry + `db.bind.dispose()` around `stage_validated_extraction`.
- **`app/api/routes.py`**: Replaced N+1 queries in `get_job_candidates_trace` with batch queries and raised `max_results` from `2` to `3` in `analyze_innovation_description`.

### Innovation Analysis, Dashboard UI & Recovery Script
- **`app/innovation/analysis.py`**:
  - Expanded `_QUERY_TERM_EXPANSIONS` (`ftw`, `hrt`, `do`, `tn`, `tp`, `cod`, `bod`, `tss`, `bmp`, `no3`), `_PLURAL_NORMALIZATION`, chemical formula normalization (`NO 3 -N` → `no3 n`), and `_concept_base_key` (grouping `(ABBR)` and `System`/`Subsystem` equivalents).
  - Updated `_trace` to support equivalent `seed_ids` and `secondary_ids` (including acronym-linked subsystems such as `FTW coverage ratio`) up to `MAX_TRACE_PATHS = 20`.
  - Added `_architecture_links` (2-hop structural/principle/model-binding edges + cited-paper links), `_reference_models`, `_topic_findings` (verified entity-level design factors & constraints), and `_related_documents`.
  - Deduplicated `_reported_values` by normalized `(value, unit, source)` and stripped duplicate `%` suffixes; fixed `application_supported` scope checks (`_SCOPE_FILLERS`, `_normalize_scope_tokens`).
- **`app/web/index.html`**:
  - Updated `renderInnovationSubgraph`, `renderInnovation`, and `renderInnovationCalculations` to render dashed structural/principle/model-binding edges, `System composition & governing principles`, `Verified source findings on design factors & constraints`, `Extracted reference equations from source literature`, `Evidence sources referenced`, and clean measurement units.
- **`scripts/recheck_knowledge_evidence.py`**: Expanded filter to include `VERIFIED_PASSAGE`, `VERIFIED`, and `NEEDS_REVIEW` non-heuristic records, raised `--limit` cap to `5000`, added `--all` mode, progress logging, `sync_approved_to_graph`, and coverage reporting.

### Tests
- **`tests/test_automatic_knowledge.py`**: Updated `INSUFFICIENT_EVIDENCE` assertions and added `test_automatic_graph_growth_ftw_ligatures_units_clauses_and_unattached_model` and `test_relationship_passage_supports_root_zone_model_dev_and_root_surface_area`.
- **`tests/test_innovation_analysis_workflow.py`**: Updated retired `/reviews/.../action` (`410`) check and added `test_analysis_merges_equivalent_aliases_structural_architecture_reference_equations_and_scope` (covering equivalent aliases, structural links, measurement deduplication, reference equations, `topic_findings`, and scope matching).
- **`tests/test_research_outcomes_and_trace.py`**: Updated retired `/api/v1/reviews/.../action` (`410`) check to verify automatic evaluation via `evaluate_document_candidates`.
- **`tests/test_quota_recovery_and_simulation.py`**: Adjusted `chunk0_text` length (`11940` `"A"`s) in `test_chunk_resume_and_extraction_cache_prevents_duplicates` so 2-page splitting matches cleanly.

---

## 3. Verification & Live State

- **Supabase Recovery Runs**:
  - `scripts/recheck_knowledge_evidence.py --limit 500 --apply`: checked `69` documents, promoted `+154` entities, `+17` relationships, `+20` properties, `+5` models; scientific coverage rose from `92 nodes, 6 edges` to `246 nodes, 23 edges`.
  - `scripts/recheck_knowledge_evidence.py --limit 30 --apply`: promoted `+1` entity, `+3` relationships; synchronized graph to `288 nodes, 80 edges` and scientific coverage to `272 nodes, 28 edges`.
- **Full Offline Pytest Suite** (`python -m pytest -q -p no:cacheprovider --ignore=tests/test_live_sources_integration.py`): **`150 passed in 32.08s`** (`0` failed; live external source tests excluded).
- **Live Server**: Restarted `run.py` on `http://127.0.0.1:8000` (PID `2364`, daemon `task-664`) and verified `POST /api/v1/innovation/analyze` on the FTW stormwater query (`26` subgraph nodes, `13` edges, `4` downstream paths, `1` upstream path, `8` architecture links, `6` deduplicated measurements, `25` topic findings across `13` papers, `application_supported: true`).
