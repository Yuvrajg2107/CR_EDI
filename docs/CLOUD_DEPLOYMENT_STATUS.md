# Cloud Deployment Status

| Component | Status | Notes |
|---|---|---|
| Phase 0: Audit & Backup | IMPLEMENTED | Consistent SQLite backup (`110` docs) + source zip created in `backups/cloud_migration_pre/` |
| Phase 1-2: OCI Always Free Infrastructure Scripts | IMPLEMENTED | `infrastructure/` (`preflight.py`, `provision.py`, `recover.py`) verified in dry-run (`1,488 OCPU-h`, `8,928 GB-h`) |
| Phase 3-4: Ubuntu ARM64 Bootstrap & Ollama Scripts | IMPLEMENTED | `deploy/bootstrap.sh`, `deploy/install_ollama.sh`, `scripts/benchmark_ollama.py` |
| Phase 5: Ollama Provider Adapter & Gateway | MOCK_TESTED | `app/providers/ollama_client.py` + `app/ai/gateway.py` |
| Phase 11-12: Google Drive API Backend & OAuth Helper | MOCK_TESTED | `app/storage/google_drive_client.py` + `scripts/authorize_google_drive.py` |
| Phase 13: Safe Cleanup Manager | MOCK_TESTED | `app/storage/cleanup_manager.py` (disabled by default, 9-gate check) |
| Phase 16-18: Independent Worker, systemd, Backup/Restore | IMPLEMENTED | `worker.py`, `deploy/systemd/*.service|timer`, `deploy/backup.sh`, `deploy/restore.sh` |
| Phase 19: GitHub Actions Watchdog | IMPLEMENTED | `.github/workflows/forger-watchdog.yml` (monitoring-only default) |
| Phase 22-26: Cloud Config, API, Tests | MOCK_TESTED | `.env.cloud.example`, `/api/v1/cloud/status`, `tests/test_cloud_ollama_drive_cleanup.py` (4/4 passed) |
| Phase 27: Live Cloud Acceptance Tests | AWAITING_USER_AUTHORIZATION | Requires OCI auth/capacity, GitHub `gh auth login`, and Google OAuth consent |
