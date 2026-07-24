# error_recovery/error_memory.py
"""错误记忆 — 缓存错误→恢复策略映射，避免重复分析"""

import hashlib
from datetime import datetime, timezone
from typing import Optional
from collections import OrderedDict


class ErrorMemory:
    """错误记忆缓存

    作用:
    1. 相同错误再次出现时，优先复用历史恢复策略
    2. 避免重复调用 LLM 分析
    3. 跟踪每个策略的成功率

    用法:
        memory = ErrorMemory()
        strategy = memory.lookup(error_hash)  # 查历史
        memory.remember(error_hash, strategy, success=True)  # 记录结果
    """

    def __init__(self, max_entries: int = 200):
        self._store: OrderedDict[str, dict] = OrderedDict()
        self.max_entries = max_entries

    def hash_error(self, error_type: str, exception_type: str, message: str) -> str:
        """计算错误指纹。

        Args:
            error_type: 错误类型。
            exception_type: 异常类型名称。
            message: 错误消息。

        Returns:
            MD5 哈希前12位作为错误指纹。
        """
        raw = f"{error_type}:{exception_type}:{message[:200]}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def lookup(self, error_hash: str) -> Optional[dict]:
        """查找历史恢复策略

        Returns:
            None 或 {"strategy": str, "confidence": float, "success_count": int, "total_count": int}
        """
        entry = self._store.get(error_hash)
        if entry is None:
            return None
        # 如果历史成功率 < 50%，不推荐复用
        if entry["total_count"] > 3 and entry["success_rate"] < 0.5:
            return None
        return {
            "strategy": entry["strategy"],
            "confidence": entry["success_rate"],
            "success_count": entry["success_count"],
            "total_count": entry["total_count"],
        }

    def remember(self, error_hash: str, strategy: str, success: bool) -> None:
        """记录一次恢复结果。"""
        if error_hash in self._store:
            entry = self._store[error_hash]
            entry["total_count"] += 1
            if success:
                entry["success_count"] += 1
            entry["success_rate"] = entry["success_count"] / entry["total_count"]
            entry["last_seen"] = datetime.now(timezone.utc).isoformat()
            entry["last_strategy"] = strategy
        else:
            # LRU 淘汰
            if len(self._store) >= self.max_entries:
                self._store.popitem(last=False)
            self._store[error_hash] = {
                "strategy": strategy,
                "success_count": 1 if success else 0,
                "total_count": 1,
                "success_rate": 1.0 if success else 0.0,
                "first_seen": datetime.now(timezone.utc).isoformat(),
                "last_seen": datetime.now(timezone.utc).isoformat(),
                "last_strategy": strategy,
            }

    def get_stats(self) -> dict:
        """获取记忆统计"""
        total = len(self._store)
        if total == 0:
            return {"total_entries": 0, "avg_success_rate": 0, "top_strategies": []}

        rates = [e["success_rate"] for e in self._store.values()]
        avg_rate = sum(rates) / len(rates)

        # 最成功的策略 top 5
        top = sorted(self._store.items(), key=lambda x: x[1]["success_rate"], reverse=True)[:5]
        top_strategies = [
            {"error_hash": h, "strategy": e["strategy"], "success_rate": e["success_rate"]}
            for h, e in top
        ]

        return {
            "total_entries": total,
            "avg_success_rate": round(avg_rate, 3),
            "top_strategies": top_strategies,
        }

    def clear(self) -> None:
        """清空所有错误记忆。"""
        self._store.clear()


# 全局单例
_memory: Optional[ErrorMemory] = None


def get_error_memory() -> ErrorMemory:
    """获取全局 ErrorMemory 单例。"""
    global _memory
    if _memory is None:
        _memory = ErrorMemory()
    return _memory
