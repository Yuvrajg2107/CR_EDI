# Security & Prompt Injection Protection

## ChainReaction of Innovation Platform

---

## 1. Threat Model & Untrusted Data Principles

All external documents, web queries, research papers, patents, and API responses are treated as **untrusted data**.

### Potential Attack Vectors Addressed:
1. **Prompt Injection / Jailbreak in External Documents:** Malicious text designed to hijack AI extraction instructions or execute arbitrary system directives.
2. **Path Traversal Attacks:** External filenames attempting to write outside designated storage (e.g. `../../windows/system32`).
3. **Secret Leakage:** Accidental exposure of `GEMINI_API_KEY` or database credentials in logs or API responses.
4. **Denial of Service via Huge Downloads:** Malicious or oversized files exhausting RAM or disk storage.

---

## 2. Implemented Defense Mechanisms

### 2.1 Prompt Injection Sanitization (`app/core/security.py`)
- Regular expression filtering scans and redacts common injection markers:
  - `ignore previous instructions`
  - `you are now a...`
  - `reveal the secret / api key`
- Delimiter neutralization: Replaces markdown code blocks and backticks (` ```json ` &rarr; `[FORMAT_BLOCK]`) to prevent LLM parser escape.
- Input length truncation: Caps analyzed chunk size to 35,000 characters.

### 2.2 Path Traversal Defense
`safe_file_path(base_dir, filename)` resolves the absolute path and verifies it resides strictly inside the designated `storage/documents` folder, stripping any path traversal elements.

### 2.3 Secret Masking
`SafeFormatter` in `app/core/logging_config.py` intercepts all log records and automatically replaces API keys with `[GEMINI_API_KEY_PROTECTED]`.

### 2.4 Download Limits & Network Timeouts
- Maximum file size: 25 MB (`MAX_DOWNLOAD_SIZE_BYTES`).
- Connection timeout: 25 seconds (`HTTP_REQUEST_TIMEOUT_SECONDS`).
- Standard polite User-Agent identifying the platform.

