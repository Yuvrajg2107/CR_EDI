# Temporary Document Lifecycle & Cleanup Policy

## 1. Lifecycle States

1. `DISCOVERED` -> Metadata registered in `chainreaction.documents`.
2. `DOWNLOADED` -> Authorized source downloaded locally (`storage/temp/documents/`) and SHA-256 computed.
3. `TEMP_STORED` -> Uploaded to private Supabase Storage bucket `chainreaction-temp-documents` under `research/<document_id>/<sha256>.<ext>` and verified.
4. `EXTRACTED` -> Local Ollama knowledge extraction and validation completed.
5. `CLEANUP_PENDING` -> Knowledge and supporting evidence durably committed to PostgreSQL; 17-condition safety gate satisfied; cleanup outbox job recorded in `document_cleanup_jobs`.
6. `TEMP_DOCUMENT_DELETED` (`archive_status = SOURCE_FILE_REMOVED_AFTER_PROCESSING`) -> Remote object deleted via official Supabase Storage API (never direct SQL on `storage.objects`), absence verified, and eligible local temp files removed.
7. `CLEANUP_FAILED` -> Bounded exponential backoff retry preserved; permanent scientific records remain intact.

## 2. Mandatory Deletion Safety Gate

Temporary documents are NEVER deleted until:
- Download, SHA-256, preprocessing, and extraction are complete.
- Structured knowledge is committed and readable in PostgreSQL (or explicitly marked `NO_RELEVANT_CONTENT_REVIEWED`).
- Supporting evidence passages and source metadata are preserved.
- No active processing jobs depend on the document.
- `source_review_released = TRUE` (separate from scientific claim approval).
