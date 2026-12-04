# Quota Management Architecture

- Implemented in `app/ai/quota_manager.py` (`PersistentQuotaManager`) and `app/ai/gateway.py` (`CentralAIGateway`).
- Every request carries `workload` (`CHAT` or `FORGER`) and `quota_scope` (`gemini:CHAT` or `gemini:FORGER`).
- A `20%` application safety reserve is applied uniformly (`5 RPM -> 4 RPM`, `20 RPD -> 16 RPD`, `250,000 TPM -> 200,000 TPM`).
- Oversized single requests exceeding effective TPM/TPD caps are rejected immediately with `REQUEST_TOO_LARGE` instead of looping in `WAITING_FOR_QUOTA`.
- When `FORGER` quota is exhausted, AI extraction/planning defers cleanly while deterministic collection, gap discovery, domain coverage refresh, and Google Drive archiving continue uninterrupted.
