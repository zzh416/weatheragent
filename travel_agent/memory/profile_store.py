# memory/profile_store.py
# PostgreSQL 持久化存储层（SQLite 降级）— 仅 users + user_memories

import os
from datetime import datetime
from typing import Optional

from sqlalchemy import create_engine, text


def _build_engine(db_url: str = ""):
    """优先 PostgreSQL（连接池 5-10），其次本地 SQLite（WAL 模式）。"""
    if db_url and db_url.startswith("postgresql"):
        return create_engine(db_url, pool_size=5, max_overflow=10,
                             pool_pre_ping=True, pool_recycle=3600)
    sqlite_path = db_url or os.path.join(os.path.dirname(__file__), "user_profiles.db")
    return create_engine(f"sqlite:///{sqlite_path}", connect_args={"check_same_thread": False})


def _wal_for_sqlite(engine):
    """SQLite 引擎启用 WAL 模式。"""
    if engine.url.get_backend_name() == "sqlite":
        with engine.connect() as conn:
            conn.execute(text("PRAGMA journal_mode=WAL"))
            conn.commit()


class ProfileStore:
    """持久化存储 — 用户认证 + 偏好记忆。"""

    def __init__(self, db_path: Optional[str] = None):
        from ..config import DATABASE_URL
        db_url = db_path or DATABASE_URL
        self.engine = _build_engine(db_url)
        _wal_for_sqlite(self.engine)
        self._init_db()

    def _init_db(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL, created_at TEXT
                )
            """))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS user_memories (
                    id INTEGER PRIMARY KEY,
                    user_id TEXT NOT NULL, memory_key TEXT NOT NULL,
                    memory_value TEXT NOT NULL, memory_type TEXT DEFAULT 'general',
                    importance INTEGER DEFAULT 1, created_at TEXT, updated_at TEXT,
                    UNIQUE(user_id, memory_key)
                )
            """))
            if self.engine.url.get_backend_name() == "postgresql":
                conn.execute(text(
                    "SELECT setval(pg_get_serial_sequence('user_memories', 'id'), "
                    "COALESCE((SELECT MAX(id) FROM user_memories), 1))"
                ))

    # ---- 认证 ----
    def register_user(self, username: str, password_hash: str) -> Optional[str]:
        import uuid
        user_id = uuid.uuid4().hex[:16]
        now = datetime.now().isoformat()
        try:
            with self.engine.begin() as conn:
                conn.execute(text(
                    "INSERT INTO users (user_id, username, password_hash, created_at) "
                    "VALUES (:uid, :un, :ph, :now)"
                ), {"uid": user_id, "un": username, "ph": password_hash, "now": now})
            return user_id
        except Exception:
            return None

    def authenticate_user(self, username: str) -> Optional[dict]:
        with self.engine.connect() as conn:
            row = conn.execute(text(
                "SELECT user_id, password_hash FROM users WHERE username = :un"
            ), {"un": username}).mappings().fetchone()
        return dict(row) if row else None

    def get_username(self, user_id: str) -> Optional[str]:
        with self.engine.connect() as conn:
            return conn.execute(text(
                "SELECT username FROM users WHERE user_id = :uid"
            ), {"uid": user_id}).scalar_one_or_none()

    # ---- 用户偏好记忆 ----
    def save_memory(self, user_id: str, memory_key: str, memory_value: str,
                    memory_type: str = "general", importance: int = 1):
        now = datetime.now().isoformat()
        with self.engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO user_memories (user_id, memory_key, memory_value,
                    memory_type, importance, created_at, updated_at)
                VALUES (:uid, :mk, :mv, :mt, :imp, :now, :now)
                ON CONFLICT(user_id, memory_key) DO UPDATE SET
                    memory_value = excluded.memory_value,
                    memory_type = excluded.memory_type,
                    importance = excluded.importance,
                    updated_at = excluded.updated_at
            """), {"uid": user_id, "mk": memory_key, "mv": memory_value,
                   "mt": memory_type, "imp": importance, "now": now})

    def search_memory(self, user_id: str, keyword: str = None,
                      memory_type: str = None, min_importance: int = 0) -> list[dict]:
        parts = ["SELECT * FROM user_memories WHERE user_id = :uid"]
        params = {"uid": user_id}
        if keyword:
            parts.append("AND (memory_key LIKE :kw OR memory_value LIKE :kw)")
            params["kw"] = f"%{keyword}%"
        if memory_type:
            parts.append("AND memory_type = :mt"); params["mt"] = memory_type
        if min_importance > 0:
            parts.append("AND importance >= :mi"); params["mi"] = min_importance
        parts.append("ORDER BY importance DESC, updated_at DESC")
        with self.engine.connect() as conn:
            rows = conn.execute(text(" ".join(parts)), params).mappings().fetchall()
        return [dict(r) for r in rows]

    def get_all_memories(self, user_id: str) -> list[dict]:
        return self.search_memory(user_id)

    def delete_memory(self, user_id: str, memory_key: str):
        with self.engine.begin() as conn:
            conn.execute(text(
                "DELETE FROM user_memories WHERE user_id = :uid AND memory_key = :mk"
            ), {"uid": user_id, "mk": memory_key})
