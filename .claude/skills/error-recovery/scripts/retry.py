"""retry.py — 带指数退避的重试执行器

输入: 原始执行函数信息 + 修复参数 + 重试配置
输出: {"success": bool, "result": any, "retry_count": int, "error": str}
"""

import asyncio
import time
from typing import Optional


MAX_RETRIES = 3
RETRY_DELAYS = [1.0, 2.0, 4.0]  # 指数退避


async def execute(exec_fn, args: dict, context: Optional[dict] = None, retry_config: Optional[dict] = None) -> dict:
    """带重试的执行包装器

    Args:
        exec_fn: 一个 async callable，签名为 async def fn(args, context) -> result
        args: 参数字典
        context: 执行上下文
        retry_config: 可选配置 {"max_retries": 3, "delays": [1, 2, 4]}

    Returns:
        {"success": bool, "result": any, "retry_count": int, "error": str}
    """
    config = retry_config or {}
    max_retries = config.get("max_retries", MAX_RETRIES)
    delays = config.get("delays", RETRY_DELAYS)

    last_error = None

    for attempt in range(max_retries + 1):  # 1 次原始调用 + N 次重试
        try:
            result = exec_fn(args, context)
            if asyncio.iscoroutine(result):
                result = await result

            # 检查结果是否为错误
            if isinstance(result, dict) and "error" in result:
                last_error = result["error"]
                if attempt < max_retries:
                    delay = delays[min(attempt, len(delays) - 1)]
                    await asyncio.sleep(delay)
                    continue
                return {
                    "success": False,
                    "result": result,
                    "retry_count": attempt,
                    "error": last_error,
                }

            # 成功
            return {
                "success": True,
                "result": result,
                "retry_count": attempt,
                "error": None,
            }

        except Exception as e:
            last_error = str(e)
            if attempt < max_retries:
                delay = delays[min(attempt, len(delays) - 1)]
                await asyncio.sleep(delay)
                continue
            return {
                "success": False,
                "result": None,
                "retry_count": attempt,
                "error": last_error,
            }

    return {
        "success": False,
        "result": None,
        "retry_count": max_retries,
        "error": last_error or "达到最大重试次数",
    }


def execute_sync(sync_fn, args: dict, max_retries: int = MAX_RETRIES) -> dict:
    """同步版本的重试包装器（用于非异步场景）

    Args:
        sync_fn: 同步 callable，签名为 def fn(args) -> result
        args: 参数字典
        max_retries: 最大重试次数

    Returns:
        {"success": bool, "result": any, "retry_count": int, "error": str}
    """
    last_error = None

    for attempt in range(max_retries + 1):
        try:
            result = sync_fn(args)
            if isinstance(result, dict) and "error" in result:
                last_error = result["error"]
                if attempt < max_retries:
                    time.sleep(RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)])
                    continue
                return {"success": False, "result": result, "retry_count": attempt, "error": last_error}
            return {"success": True, "result": result, "retry_count": attempt, "error": None}
        except Exception as e:
            last_error = str(e)
            if attempt < max_retries:
                time.sleep(RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)])
                continue
            return {"success": False, "result": None, "retry_count": attempt, "error": last_error}

    return {"success": False, "result": None, "retry_count": max_retries, "error": last_error or "达到最大重试次数"}
