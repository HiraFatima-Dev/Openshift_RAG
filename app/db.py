"""PostgreSQL + pgvector access: schema bootstrap and a small connection pool."""
import logging
import time
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from .config import settings

log = logging.getLogger(__name__)

_pool: ConnectionPool | None = None
_SCHEMA_LOCK_ID = 727274  # arbitrary; serialises schema setup across gunicorn workers


def _conninfo() -> str:
    return make_conninfo(
        host="localhost",
        port=5432,
        dbname="ragdb",
        user="raguser",
        password="ragpass",
        connect_timeout=5,
        # host=settings.db_host,
        # port=settings.db_port,
        # dbname=settings.db_name,
        # user=settings.db_user,
        # password=settings.db_password,
        # connect_timeout=5,
    )


def _ensure_schema(conn: psycopg.Connection) -> None:
    conn.execute("SELECT pg_advisory_lock(%s)", (_SCHEMA_LOCK_ID,))
    try:
        try:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        except psycopg.Error as exc:  # not superuser -> extension must already exist
            log.warning("Could not create 'vector' extension (%s); assuming it exists.", exc)

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id          bigserial PRIMARY KEY,
                filename    text NOT NULL,
                created_at  timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS chunks (
                id           bigserial PRIMARY KEY,
                document_id  bigint NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                chunk_index  integer NOT NULL,
                content      text NOT NULL,
                embedding    vector({int(settings.embedding_dim)}) NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS chunks_document_id_idx ON chunks (document_id)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw "
            "ON chunks USING hnsw (embedding vector_cosine_ops)"
        )
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (_SCHEMA_LOCK_ID,))


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
    conn.commit()  # pool requires the connection to be idle after configure


def init_db(retries: int = 30, delay: float = 2.0) -> None:
    """Wait for Postgres, create schema, open the pool."""
    global _pool
    if _pool is not None:
        return

    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with psycopg.connect(_conninfo(), autocommit=True) as conn:
                _ensure_schema(conn)
            break
        except psycopg.OperationalError as exc:
            last_exc = exc
            log.warning("DB not ready (attempt %d/%d): %s", attempt, retries, exc)
            time.sleep(delay)
    else:
        raise RuntimeError("Database not reachable") from last_exc

    pool = ConnectionPool(_conninfo(), min_size=1, max_size=5, configure=_configure, open=False)
    pool.open(wait=True, timeout=30)
    _pool = pool
    log.info("Database ready")


def close_db() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def connection():
    if _pool is None:
        raise RuntimeError("DB pool not initialised")
    with _pool.connection() as conn:
        yield conn


def check_db() -> None:
    with connection() as conn:
        conn.execute("SELECT 1")
