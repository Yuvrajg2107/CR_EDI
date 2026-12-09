# PostgreSQL Compatibility Audit

## 1. SQLite-Specific Patterns Identified

1. `app/database/session.py`:
   - `check_same_thread=False` and `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA foreign_keys=ON`.
   - **Resolution**: Isolated behind `_is_sqlite` dialect guard. For PostgreSQL (`_is_postgres`), configured `pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, and `SET search_path TO "chainreaction", public;` on connect. Added fail-closed check when `DATABASE_BACKEND=postgresql` and `DATABASE_ALLOW_SILENT_SQLITE_FALLBACK=false`.
2. `app/database/migrations.py`:
   - `DATETIME` and `BOOLEAN DEFAULT 0` DDL syntax.
   - **Resolution**: Added `engine.dialect.name == "postgresql"` translation to `TIMESTAMP` and `BOOLEAN DEFAULT FALSE`.
3. `app/jobs/queue.py`:
   - Non-locking candidate query in `dispatch_eligible_jobs` and thread-local `worker_id`.
   - **Resolution**: Added `with_for_update(skip_locked=True)` when `db.bind.dialect.name == "postgresql"` and persistent `settings.get_persistent_worker_id()`.
4. `app/storage/backup_service.py`:
   - SQLite-only `sqlite3.Connection.backup()` and `PRAGMA integrity_check`.
   - **Resolution**: Added PostgreSQL `pg_dump` logical backup path (`_create_postgresql_backup`) targeting `backups/postgresql/` while preserving SQLite backup for isolated offline tests.
5. `requirements.txt`:
   - Added `psycopg[binary]>=3.2.0` and `supabase>=2.10.0`.
