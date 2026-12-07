"""PostgreSQL cache shared by the skill workers."""

from functools import cache
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB

from .database import get_database_engine


_UPSERT = text("""
    INSERT INTO session_cache (cache_key, value, expires_at)
    VALUES (:key, :value, statement_timestamp() + make_interval(secs => :ttl))
    ON CONFLICT (cache_key) DO UPDATE
    SET value = EXCLUDED.value, expires_at = EXCLUDED.expires_at
""").bindparams(bindparam("value", type_=JSONB))

_CLEANUP_BATCH_SIZE = 128
_CLEANUP = text("""
    WITH expired AS (
        SELECT cache_key FROM session_cache
        WHERE expires_at <= statement_timestamp()
        ORDER BY expires_at
        LIMIT :limit
        FOR UPDATE SKIP LOCKED
    )
    DELETE FROM session_cache
    USING expired
    WHERE session_cache.cache_key = expired.cache_key
      AND session_cache.expires_at <= statement_timestamp()
""")


class SessionCache:
    """Store JSON values with database-clock expiration."""

    def __init__(self, database_url: str | None = None):
        self.engine = get_database_engine(database_url)
        with self.engine.begin() as conn:
            # Serialize first-time schema creation across application workers.
            conn.execute(text("SELECT pg_advisory_xact_lock(1464156500, 2)"))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS session_cache (
                    cache_key TEXT PRIMARY KEY,
                    value JSONB NOT NULL,
                    expires_at TIMESTAMPTZ NOT NULL
                )
            """))
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS ix_session_cache_expires_at
                ON session_cache (expires_at)
            """))

    def get(self, key: str) -> Any:
        with self.engine.connect() as conn:
            return conn.execute(text("""
                SELECT value FROM session_cache
                WHERE cache_key = :key AND expires_at > statement_timestamp()
            """), {"key": key}).scalar_one_or_none()

    def set(self, key: str, value: Any, ttl: int = 3600) -> None:
        with self.engine.begin() as conn:
            conn.execute(_UPSERT, {"key": key, "value": value, "ttl": ttl})
            conn.execute(_CLEANUP, {"limit": _CLEANUP_BATCH_SIZE})

    def delete(self, key: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM session_cache WHERE cache_key = :key"), {"key": key})


@cache
def get_session_cache() -> SessionCache:
    return SessionCache()
