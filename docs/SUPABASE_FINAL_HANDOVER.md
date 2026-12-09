# ChainReaction of Innovation — Supabase Final Handover

## Active Production Architecture

- **Authoritative Database**: Supabase PostgreSQL (`chainreaction` schema on project `dlifauqfnpyxowjvtlry`, `ap-northeast-1`, Free Plan).
- **Temporary Document Storage**: Private Supabase Storage bucket `chainreaction-temp-documents` (auto-deleted after verified extraction, durable persistence, and source-review release).
- **Local AI Runtime**: Local Ollama (`qwen3:4b` and `qwen2.5:1.5b` on `http://127.0.0.1:11434`).
- **Google Drive Dependency**: Completely removed. Existing Google Drive files remain untouched outside the application.

## Operational Commands

- Start local app + Ollama: `.\scripts\start_local.ps1`
- Check status: `.\scripts\status_local.ps1`
- Stop app: `.\scripts\stop_local.ps1`
- Second-laptop setup: See `docs/SUPABASE_TEAM_SETUP.md`
