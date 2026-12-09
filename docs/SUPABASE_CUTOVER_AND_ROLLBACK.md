# Supabase Cutover & Rollback Plan

## 1. Pre-Cutover Checklist

- [x] Pre-migration SQLite snapshot created via SQLite backup API (`backups/supabase_migration_pre/chainreaction_pre_supabase.db`, SHA-256 verified, `integrity_check = ok`, `FK_errors = 0`).
- [x] Data reconciliation completed (`0` missing records across all 5 historical backups).
- [x] Supabase PostgreSQL `chainreaction` schema (30 tables, RLS enabled) applied via Supabase MCP.
- [x] Private Storage bucket `chainreaction-temp-documents` created via Supabase MCP.
- [x] Google Drive removed from application code, config, UI, and tests.
- [x] 116 offline regression & lifecycle tests passing.
- [ ] Configure `.env` with `DATABASE_URL` (Session Pooler password) and `SUPABASE_SERVICE_ROLE_KEY`.
- [ ] Run `scripts/migrate_sqlite_to_supabase.py` (non-dry-run) and verify destination row counts.
- [ ] Authorize production cutover and restart `run.py` on PostgreSQL backend.

## 2. Rollback Procedure

Original SQLite databases (`chainreaction.db` and `backups/supabase_migration_pre/chainreaction_pre_supabase.db`) are preserved untouched.
If rollback is ever required:
1. Export any newly collected PostgreSQL records first so no scientific knowledge is lost.
2. Set `DATABASE_BACKEND=sqlite` and `DATABASE_URL=sqlite:///./chainreaction.db` in `.env`.
3. Restart the application (`.\scripts\start_local.ps1`).
