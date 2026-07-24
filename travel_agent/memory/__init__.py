# memory/__init__.py
# 长期记忆 + 用户画像系统

from typing import Optional

from .profile_store import ProfileStore
from .profile_builder import build_user_profile


class MemoryManager:
    """统一记忆管理入口

    整合 ProfileStore 和 user_memories：
    - 用户画像（偏好/统计）
    - 查询历史
    - 长期记忆（关键信息持久化）
    """

    def __init__(self, db_path: Optional[str] = None):
        self.store = ProfileStore(db_path)

    # ---- 用户画像 ----
    def get_profile(self, user_id: str) -> dict:
        """加载用户画像。"""
        return self.store.load_profile(user_id)

    def save_profile(self, user_id: str, preferences: dict, profile_text: str = "", last_city: str = "") -> None:
        self.store.save_profile(user_id, preferences, profile_text, last_city)

    def build_profile(self, user_id: str, call_llm_fn, query_sample_limit: int = 50) -> dict:
        """基于历史查询构建用户画像。"""
        return build_user_profile(user_id, self.store, call_llm_fn, query_sample_limit)

    # ---- 查询历史 ----
    def add_query(self, user_id: str, query: str, answer: str = "", city: str = "", metrics: Optional[list] = None) -> None:
        self.store.add_query(user_id, query, answer, city, metrics)

    def get_recent_queries(self, user_id: str, limit: int = 50) -> list:
        """获取最近查询记录。"""
        return self.store.get_recent_queries(user_id, limit)

    # ---- 长期记忆 ----
    def save_memory(self, user_id: str, memory_key: str, memory_value: str,
                    memory_type: str = "general", importance: int = 1) -> None:
        self.store.save_memory(user_id, memory_key, memory_value, memory_type, importance)

    def search_memory(self, user_id: str, keyword: Optional[str] = None,
                      memory_type: Optional[str] = None, min_importance: int = 0) -> list[dict]:
        """搜索用户记忆。"""
        return self.store.search_memory(user_id, keyword, memory_type, min_importance)

    def update_memory(self, user_id: str, memory_key: str,
                      memory_value: Optional[str] = None, importance: Optional[int] = None,
                      memory_type: Optional[str] = None) -> None:
        self.store.update_memory(user_id, memory_key, memory_value, importance, memory_type)

    def get_all_memories(self, user_id: str) -> list[dict]:
        """获取用户所有记忆。"""
        return self.store.get_all_memories(user_id)

    def delete_memory(self, user_id: str, memory_key: str) -> None:
        self.store.delete_memory(user_id, memory_key)


__all__ = ["ProfileStore", "build_user_profile", "MemoryManager"]
