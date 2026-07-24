# memory/profile_store.py
# SQLite 持久化存储层

import json
import os
import sqlite3
from datetime import datetime
from typing import Optional


class ProfileStore:
    """SQLite 持久化存储，管理用户画像和查询历史"""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(__file__), "user_profiles.db")
        self.db_path = db_path
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        """获取 SQLite 数据库连接。"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        """初始化数据库表结构。"""
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_profiles (
                    user_id TEXT PRIMARY KEY,
                    preferences_json TEXT DEFAULT '{}',
                    profile_text TEXT DEFAULT '',
                    total_queries INTEGER DEFAULT 0,
                    last_city TEXT DEFAULT '',
                    created_at TEXT,
                    updated_at TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS query_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT,
                    query TEXT,
                    answer TEXT,
                    city TEXT DEFAULT '',
                    metrics TEXT DEFAULT '[]',
                    timestamp TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    memory_key TEXT NOT NULL,
                    memory_value TEXT NOT NULL,
                    memory_type TEXT DEFAULT 'general',
                    importance INTEGER DEFAULT 1,
                    created_at TEXT,
                    updated_at TEXT,
                    UNIQUE(user_id, memory_key)
                )
            """)
            conn.commit()

    # ---- 用户画像 ----

    def load_profile(self, user_id: str) -> dict:
        """加载用户画像，首次返回默认空数据"""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)
            ).fetchone()

        if row is None:
            return {
                "user_id": user_id,
                "preferences_json": "{}",
                "profile_text": "",
                "total_queries": 0,
                "last_city": "",
                "created_at": "",
                "updated_at": "",
            }

        return {
            "user_id": row["user_id"],
            "preferences_json": row["preferences_json"],
            "profile_text": row["profile_text"],
            "total_queries": row["total_queries"],
            "last_city": row["last_city"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def save_profile(self, user_id: str, preferences: dict, profile_text: str = "",
                     last_city: str = "") -> None:
        """保存/更新用户画像"""
        now = datetime.now().isoformat()
        preferences_json = json.dumps(preferences, ensure_ascii=False)
        total_queries = preferences.get("query_count", 0)

        with self._get_conn() as conn:
            existing = conn.execute(
                "SELECT user_id, created_at FROM user_profiles WHERE user_id = ?",
                (user_id,)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE user_profiles
                    SET preferences_json = ?, profile_text = ?,
                        total_queries = ?, last_city = ?, updated_at = ?
                    WHERE user_id = ?
                """, (preferences_json, profile_text, total_queries, last_city, now, user_id))
            else:
                conn.execute("""
                    INSERT INTO user_profiles
                        (user_id, preferences_json, profile_text, total_queries,
                         last_city, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (user_id, preferences_json, profile_text, total_queries,
                      last_city, now, now))
            conn.commit()

    def save_profile_text(self, user_id: str, profile_text: str):
        """仅更新画像文本"""
        now = datetime.now().isoformat()
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE user_profiles
                SET profile_text = ?, updated_at = ?
                WHERE user_id = ?
            """, (profile_text, now, user_id))
            conn.commit()

    # ---- 查询历史 ----

    def add_query(self, user_id: str, query: str, answer: str = "",
                  city: str = "", metrics: list = None):
        """记录一条查询到历史"""
        now = datetime.now().isoformat()
        metrics_json = json.dumps(metrics if metrics else [], ensure_ascii=False)

        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO query_history (user_id, query, answer, city, metrics, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (user_id, query, answer, city, metrics_json, now))
            conn.commit()

    def get_recent_queries(self, user_id: str, limit: int = 50) -> list:
        """获取最近 N 条查询记录"""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT query, answer, city, metrics, timestamp "
                "FROM query_history WHERE user_id = ? "
                "ORDER BY id DESC LIMIT ?",
                (user_id, limit)
            ).fetchall()

        return [dict(row) for row in reversed(rows)]

    def get_query_count(self, user_id: str) -> int:
        """获取用户总查询数"""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM query_history WHERE user_id = ?",
                (user_id,)
            ).fetchone()
            return row["cnt"] if row else 0

    def get_queries_since(self, user_id: str, since_timestamp: str) -> int:
        """获取自某个时间点以来的新查询数量"""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM query_history "
                "WHERE user_id = ? AND timestamp > ?",
                (user_id, since_timestamp)
            ).fetchone()
            return row["cnt"] if row else 0

    # ---- 用户记忆 (user_memories) ----

    def save_memory(self, user_id: str, memory_key: str, memory_value: str,
                    memory_type: str = "general", importance: int = 1):
        """保存一条用户记忆（长期记忆）

        Args:
            user_id: 用户ID
            memory_key: 记忆键（如 "preferred_cities", "travel_style"）
            memory_value: 记忆值
            memory_type: 记忆类型（general/preference/constraint/note）
            importance: 重要程度 1-5
        """
        now = datetime.now().isoformat()
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO user_memories (user_id, memory_key, memory_value,
                    memory_type, importance, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, memory_key) DO UPDATE SET
                    memory_value = excluded.memory_value,
                    memory_type = excluded.memory_type,
                    importance = excluded.importance,
                    updated_at = excluded.updated_at
            """, (user_id, memory_key, memory_value, memory_type, importance, now, now))
            conn.commit()

    def search_memory(self, user_id: str, keyword: str = None,
                      memory_type: str = None, min_importance: int = 0) -> list[dict]:
        """搜索用户记忆

        Args:
            user_id: 用户ID
            keyword: 搜索关键词（在 memory_key 和 memory_value 中模糊匹配）
            memory_type: 筛选记忆类型
            min_importance: 最低重要度

        Returns:
            匹配的记忆列表
        """
        with self._get_conn() as conn:
            query = "SELECT * FROM user_memories WHERE user_id = ?"
            params = [user_id]

            if keyword:
                query += " AND (memory_key LIKE ? OR memory_value LIKE ?)"
                params.extend([f"%{keyword}%", f"%{keyword}%"])

            if memory_type:
                query += " AND memory_type = ?"
                params.append(memory_type)

            if min_importance > 0:
                query += " AND importance >= ?"
                params.append(min_importance)

            query += " ORDER BY importance DESC, updated_at DESC"

            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def update_memory(self, user_id: str, memory_key: str,
                      memory_value: str = None, importance: int = None,
                      memory_type: str = None):
        """更新一条记忆的部分字段

        Args:
            user_id: 用户ID
            memory_key: 记忆键
            memory_value: 新的记忆值（可选）
            importance: 新的重要度（可选）
            memory_type: 新的记忆类型（可选）
        """
        now = datetime.now().isoformat()
        with self._get_conn() as conn:
            updates = ["updated_at = ?"]
            params = [now]

            if memory_value is not None:
                updates.append("memory_value = ?")
                params.append(memory_value)
            if importance is not None:
                updates.append("importance = ?")
                params.append(importance)
            if memory_type is not None:
                updates.append("memory_type = ?")
                params.append(memory_type)

            params.extend([user_id, memory_key])
            conn.execute(
                f"UPDATE user_memories SET {', '.join(updates)} "
                f"WHERE user_id = ? AND memory_key = ?",
                params
            )
            conn.commit()

    def get_all_memories(self, user_id: str) -> list[dict]:
        """获取用户的所有记忆，按重要性排序"""
        return self.search_memory(user_id)

    def delete_memory(self, user_id: str, memory_key: str):
        """删除一条记忆"""
        with self._get_conn() as conn:
            conn.execute(
                "DELETE FROM user_memories WHERE user_id = ? AND memory_key = ?",
                (user_id, memory_key)
            )
            conn.commit()
