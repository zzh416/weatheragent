# memory/__init__.py
# 用户偏好记忆系统

from typing import Optional

from .profile_store import ProfileStore
from .session_cache import SessionCache, get_session_cache


class MemoryManager:
    """统一记忆管理 — 仅存偏好记忆。"""

    def __init__(self, database_url: Optional[str] = None):
        self.store = ProfileStore(database_url)

    def save_memory(self, user_id: str, memory_key: str, memory_value: str,
                    memory_type: str = "general", importance: int = 1) -> None:
        self.store.save_memory(user_id, memory_key, memory_value, memory_type, importance)

    def search_memory(self, user_id: str, keyword: Optional[str] = None,
                      memory_type: Optional[str] = None, min_importance: int = 0) -> list[dict]:
        return self.store.search_memory(user_id, keyword, memory_type, min_importance)

    def get_all_memories(self, user_id: str) -> list[dict]:
        return self.store.get_all_memories(user_id)

    def delete_memory(self, user_id: str, memory_key: str) -> None:
        self.store.delete_memory(user_id, memory_key)


__all__ = ["ProfileStore", "MemoryManager", "SessionCache", "get_session_cache"]
