# error_recovery/retry_manager.py
"""重试管理器 — 管理 Skill/Tool/MCP 重试逻辑"""

import asyncio
import time
from typing import Callable, Optional


class RetryManager:
    """重试管理器

    支持:
    - 指数退避 (1s → 2s → 4s)
    - 最大重试次数 (默认3)
    - 可恢复错误判断
    - 重试回调

    用法:
        mgr = RetryManager(max_retries=3)
        result = await mgr.retry(
            lambda: skill_loader.execute("weather_current", args, context),
            error_type="skill_error"
        )
    """

    def __init__(self, max_retries: int = 3, base_delay: float = 1.0):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self._retry_count: dict[str, int] = {}  # error_hash → retry count

    async def retry(
        self,
        fn: Callable,
        error_hash: str = "",
        on_retry: Callable = None,
    ) -> dict:
        """执行带重试的函数

        Args:
            fn: 异步函数，返回 dict (可能包含 "error" 键)
            error_hash: 错误指纹（用于跟踪重试次数）
            on_retry: 每次重试前的回调 async def on_retry(attempt, delay)

        Returns:
            {"success": bool, "result": any, "attempts": int, "error": str}
        """
        last_error = ""
        attempts = 0

        for attempt in range(self.max_retries + 1):
            attempts = attempt + 1
            try:
                result = fn()
                if asyncio.iscoroutine(result):
                    result = await result

                # 检查结果是否包含错误
                if isinstance(result, dict) and "error" in result:
                    error_msg = result["error"]
                    # Skill 被取消 — 不可重试
                    if "取消" in str(error_msg) or "cancelled" in str(error_msg).lower():
                        return {
                            "success": False, "result": result,
                            "attempts": attempts, "error": error_msg,
                        }
                    # MCP 不可用 — 不重试（已经知道不可用）
                    if "缺少" in str(error_msg) or "不可用" in str(error_msg):
                        return {
                            "success": False, "result": result,
                            "attempts": attempts, "error": error_msg,
                        }
                    last_error = error_msg
                else:
                    return {
                        "success": True, "result": result,
                        "attempts": attempts, "error": None,
                    }

            except asyncio.CancelledError:
                return {
                    "success": False, "result": None,
                    "attempts": attempts, "error": "任务被取消",
                }
            except Exception as e:
                last_error = str(e)

            # 重试前等待
            if attempt < self.max_retries:
                delay = self.base_delay * (2 ** attempt)
                if on_retry:
                    await on_retry(attempt + 1, delay)
                await asyncio.sleep(delay)

        return {
            "success": False,
            "result": None,
            "attempts": attempts,
            "error": last_error or "达到最大重试次数",
        }

    def should_retry(self, error_type: str, error_message: str) -> bool:
        """判断错误是否应该重试"""
        msg = error_message.lower()

        # 不可重试
        no_retry = [
            "缺少 api key", "不可用（缺少", "已跳过",
            "取消", "cancelled",
        ]
        if any(kw in msg for kw in no_retry):
            return False

        # 可重试
        retryable = [
            "timeout", "connection", "closed", "失败",
            "异常", "incomplete", "busy",
        ]
        return any(kw in msg for kw in retryable)


# 全局单例
_manager: Optional[RetryManager] = None


def get_retry_manager() -> RetryManager:
    """获取全局 RetryManager 单例。"""
    global _manager
    if _manager is None:
        _manager = RetryManager()
    return _manager
