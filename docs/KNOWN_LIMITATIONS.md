# Known Limitations & Honest Engineering Disclosures

1. **Live AI Verification Awaits User Credentials:** Gemini (`gemini-4-hydrogen` / `gemini-3.8-flash`) and Groq (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`) adapters are implemented with official SDKs (`google-genai 3.3.0`, `groq 1.7.0`) and tested via `MockAIProviderAdapter`. Live model availability on the user's specific accounts must be verified with `.\scripts\smoke_test_live.ps1`.
2. **Legacy Database Records Quarantined:** Phase 0/10 audit found all 252 existing `evidence_records` and 96 `VERIFIED` entities / 196 `VERIFIED` relationships / 56 `VERIFIED` math models in `chainreaction.db` came from the legacy heuristic fallback. They were preserved (not deleted) and moved to `NEEDS_REVIEW` so they do not pollute approved graph views.
3. **Google Drive Cloud Sync Confirmation:** Copying files to a Google Drive for Desktop sync folder stages them locally (`STAGED_IN_SYNC_FOLDER`). Independent confirmation that Drive has finished uploading to Google's cloud is not assumed automatically, so `ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD` remains `false`.
4. **Metadata-Only Sources:** Several portals (e.g., `WIPO PATENTSCOPE`, `Manufacturer Datasheet Portal`, `Crossref`, `NIST Technical Publications`) provide metadata/index links rather than direct full-text PDFs.
5. **External Network Required for Live Source Discovery:** While offline reasoning, graph exploration, saved reports, and local documents work without internet, live source queries require outbound HTTPS access.
6. **Vector Search Not Used:** Retrieval currently uses SQLite keyword/metadata queries and NetworkX graph traversal, which is reliable and zero-cost; semantic vector indexing can be added later if corpus size grows substantially.

