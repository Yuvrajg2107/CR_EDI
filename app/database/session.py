"""Database engine, sessionmaker, dialect-aware concurrency settings, and migration runner."""

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker, Session
from app.core.config import settings
from app.models.database import Base
from app.database.migrations import run_safe_migrations


def _validate_database_configuration() -> str:
    url = (settings.DATABASE_URL or "").strip()
    backend = (settings.DATABASE_BACKEND or "sqlite").strip().lower()
    if backend == "postgresql" and not url.startswith("postgresql"):
        if settings.is_vercel:
            from pathlib import Path
            tmp_db = Path("/tmp/chainreaction/chainreaction.db")
            tmp_db.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{tmp_db}"
        if not settings.DATABASE_ALLOW_SILENT_SQLITE_FALLBACK:
            raise RuntimeError(
                "DATABASE_BACKEND is set to 'postgresql' but DATABASE_URL is not a PostgreSQL URL, "
                "and DATABASE_ALLOW_SILENT_SQLITE_FALLBACK is false."
            )
    if url.startswith("sqlite:///"):
        from pathlib import Path
        try:
            Path(url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return url


_db_url = _validate_database_configuration()
_is_sqlite = _db_url.startswith("sqlite")
_is_postgres = _db_url.startswith("postgresql")

connect_args = {}
engine_kwargs = {"pool_pre_ping": True}

if _is_sqlite:
    connect_args = {"check_same_thread": False, "timeout": 30}
elif _is_postgres:
    connect_args = {
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 5,
    }
    engine_kwargs["pool_size"] = 3
    engine_kwargs["max_overflow"] = 3
    engine_kwargs["pool_timeout"] = 30
    engine_kwargs["pool_recycle"] = 180

engine = create_engine(
    _db_url,
    connect_args=connect_args,
    **engine_kwargs,
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()
elif _is_postgres:
    @event.listens_for(engine, "connect")
    def _set_postgres_search_path(dbapi_conn, _connection_record):
        schema = settings.DATABASE_SCHEMA or "chainreaction"
        with dbapi_conn.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', quote_ident(%s), false)", (schema,))
        dbapi_conn.commit()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db(target_engine=None):
    """Create missing tables and apply safe additive schema migrations."""
    eng = target_engine or engine
    with eng.begin() as conn:
        schema = None
        if conn.dialect.name == "postgresql":
            schema = settings.DATABASE_SCHEMA or "chainreaction"
            identifier = conn.dialect.identifier_preparer.quote_identifier(schema)
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_name, 0))"),
                {"lock_name": f"chainreaction-schema:{schema}"},
            )
            if not inspect(conn).has_schema(schema):
                conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {identifier}"))
            conn.execute(text(f"SET LOCAL search_path TO {identifier}"))
        Base.metadata.create_all(bind=conn)
        run_safe_migrations(conn, schema=schema)


def get_db():
    """FastAPI dependency for obtaining a database session."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
