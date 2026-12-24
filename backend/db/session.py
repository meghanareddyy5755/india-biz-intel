from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker

from backend.config import get_settings
from backend.db.models import Base

SCHEMA_SQL_PATH = Path(__file__).resolve().parent / "schema.sql"


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if database_url.startswith("sqlite:///") and database_url != "sqlite:///:memory:":
        url = make_url(database_url)
        if url.database and url.database != ":memory:":
            db_path = Path(url.database)
            if not db_path.is_absolute():
                db_path = Path.cwd() / db_path
            db_path.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_settings().database_url
    _ensure_sqlite_parent_dir(url)

    is_sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(
        url,
        connect_args=connect_args,
        future=True,
        pool_pre_ping=not is_sqlite,
    )

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()

    return engine


def is_postgres(engine: Engine) -> bool:
    return engine.dialect.name == "postgresql"


def init_db(engine: Engine | None = None) -> None:
    """Initialize schema: schema.sql on PostgreSQL, metadata.create_all on SQLite."""
    target_engine = engine or get_engine()
    if is_postgres(target_engine):
        ddl = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
        raw_conn = target_engine.raw_connection()
        try:
            with raw_conn.cursor() as cur:
                cur.execute(ddl)
            raw_conn.commit()
        finally:
            raw_conn.close()
    else:
        Base.metadata.create_all(bind=target_engine)
        # Lightweight additive migrations for existing SQLite databases
        with target_engine.begin() as conn:
            exp_cols = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(export_logs)").fetchall()
            }
            if exp_cols and "workspace_id" not in exp_cols:
                conn.exec_driver_sql(
                    "ALTER TABLE export_logs ADD COLUMN workspace_id INTEGER REFERENCES workspaces(id)"
                )
            biz_cols = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(businesses)").fetchall()
            }
            if biz_cols and "foursquare_record_id" not in biz_cols:
                conn.exec_driver_sql(
                    "ALTER TABLE businesses ADD COLUMN foursquare_record_id INTEGER REFERENCES raw_foursquare_places(id)"
                )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _session_factory
    if _engine is None:
        _engine = create_db_engine()
        _session_factory = sessionmaker(
            bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def SessionLocal() -> Session:
    return get_session_factory()()


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
