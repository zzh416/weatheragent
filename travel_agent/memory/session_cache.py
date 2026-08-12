# memory/session_cache.py
"""Redis 会话缓存 — Agent 状态 / 临时数据。Redis 不可用时自动降级为内存 dict。"""

import json
import time
from typing import Any, Optional
from ..config import REDIS_URL


class SessionCache:
    """轻量会话缓存。

    - 有 Redis 时：持久化 + TTL，跨进程共享
    - 无 Redis 时：内存 dict，单进程有效
    """

    def __init__(self, redis_url: str = ""):
        """初始化时尝试连接 Redis，连接失败则自动降级为内存 dict 作为缓存后端。"""
        self._redis = None
        self._fallback: dict[str, tuple[Any, float]] = {}  # key → (value, expiry)
        url = redis_url or REDIS_URL
        if url:
            try:
                import redis as _redis
                self._redis = _redis.from_url(url, decode_responses=True)
                self._redis.ping()
            except Exception:
                pass

    @property
    def available(self) -> bool:
        """检测 Redis 连接是否可用。"""
        return self._redis is not None

    def get(self, key: str) -> Optional[Any]:
        """Redis get 取值，降级时从内存 dict 读取并检查 TTL 过期。"""
        if self._redis:
            raw = self._redis.get(key)
            return json.loads(raw) if raw else None

        # 内存降级
        entry = self._fallback.get(key)
        if entry is None:
            return None
        value, expiry = entry
        if expiry and time.time() > expiry:
            del self._fallback[key]
            return None
        return value

    def set(self, key: str, value: any, ttl: int = 3600) -> None:
        """Redis setex 写入 TTL，降级时存入内存 dict 并记录过期时间戳。"""
        if self._redis:
            self._redis.setex(key, ttl, json.dumps(value, ensure_ascii=False))
        else:
            self._fallback[key] = (value, time.time() + ttl if ttl else 0)

    def delete(self, key: str) -> None:
        """Redis delete 删除键，降级时从内存 dict pop 移除。"""
        if self._redis:
            self._redis.delete(key)
        else:
            self._fallback.pop(key, None)

    def clear(self) -> None:
        """清空当前会话缓存（仅降级模式有效，Redis 慎用 FLUSHALL）。"""
        if self._redis:
            pass  # 不自动 FLUSHALL，避免误删其他 key
        else:
            self._fallback.clear()

    def incr(self, key: str, ttl: int = 3600) -> int:
        """自增计数器，返回新值。"""
        if self._redis:
            val = self._redis.incr(key)
            self._redis.expire(key, ttl)
            return val
        current = self.get(key) or 0
        current += 1
        self.set(key, current, ttl)
        return current


# 全局单例
_cache: Optional[SessionCache] = None


def get_session_cache() -> SessionCache:
    """用单例模式获取全局 SessionCache 实例。"""
    global _cache
    if _cache is None:
        _cache = SessionCache()
    return _cache
