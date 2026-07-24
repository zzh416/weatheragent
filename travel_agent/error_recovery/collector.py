# error_recovery/collector.py
"""错误收集器 — 统一入口，分类路由"""

import asyncio
import json
from typing import Optional

from .models import ErrorType, ErrorRecord
from .logger import ErrorLogger


# 异常类型 → ErrorType 映射表
_EXCEPTION_MAP = {
    "KeyError": ErrorType.VALIDATION_ERROR,
    "TypeError": ErrorType.VALIDATION_ERROR,
    "ValueError": ErrorType.VALIDATION_ERROR,
    "AttributeError": ErrorType.PYTHON_ERROR,
    "json.JSONDecodeError": ErrorType.VALIDATION_ERROR,
    "json.decoder.JSONDecodeError": ErrorType.VALIDATION_ERROR,
    "TimeoutError": ErrorType.TIMEOUT_ERROR,
    "asyncio.TimeoutError": ErrorType.TIMEOUT_ERROR,
    "asyncio.CancelledError": ErrorType.CANCELLED_ERROR,
    "ConnectionError": ErrorType.MCP_ERROR,
    "RuntimeError": ErrorType.PYTHON_ERROR,
}


def _classify_error(exception: Exception) -> ErrorType:
    """根据异常类型自动分类。

    Args:
        exception: 待分类的异常对象。

    Returns:
        对应的错误类型枚举。
    """
    cls_name = type(exception).__name__
    qual_name = f"{type(exception).__module__}.{cls_name}"

    if qual_name in _EXCEPTION_MAP:
        return _EXCEPTION_MAP[qual_name]
    if cls_name in _EXCEPTION_MAP:
        return _EXCEPTION_MAP[cls_name]

    # 检查是否包含 MCP 相关
    msg = str(exception).lower()
    if any(kw in msg for kw in ["mcp", "cancel scope", "connection closed"]):
        return ErrorType.MCP_ERROR
    if any(kw in msg for kw in ["llm", "openai", "api key", "token"]):
        return ErrorType.LLM_ERROR

    return ErrorType.UNKNOWN_ERROR


class ErrorCollector:
    """错误收集器单例

    用法:
        collector = ErrorCollector()
        collector.capture_error(exception, error_type=ErrorType.SKILL_ERROR,
                                agent_name="weather", skill_name="weather_current")
    """

    def __init__(self, error_logger: ErrorLogger = None):
        self.error_logger = error_logger or ErrorLogger()
        self._session_errors: list[ErrorRecord] = []

    def capture_error(
        self,
        exception: Exception,
        error_type: Optional[ErrorType] = None,
        agent_name: str = "",
        skill_name: str = "",
        tool_name: str = "",
        mcp_server: str = "",
        context: Optional[dict] = None,
    ) -> ErrorRecord:
        """统一错误捕获入口

        Args:
            exception: 捕获的异常对象
            error_type: 错误类型（为 None 时自动分类）
            agent_name: 发生错误的 Agent 名称
            skill_name: 发生错误的 Skill 名称
            tool_name: 发生错误的 Tool 名称
            mcp_server: 发生错误的 MCP Server 名称
            context: 错误发生时的上下文快照

        Returns:
            ErrorRecord
        """
        if error_type is None:
            error_type = _classify_error(exception)

        record = self.error_logger.log_error(
            error_type=error_type.value if isinstance(error_type, ErrorType) else error_type,
            exception=exception,
            agent_name=agent_name,
            skill_name=skill_name,
            tool_name=tool_name,
            mcp_server=mcp_server,
            context=context,
        )

        self._session_errors.append(record)
        return record

    def capture_error_dict(
        self,
        error_dict: dict,
        error_type: ErrorType = ErrorType.SKILL_ERROR,
        agent_name: str = "",
        skill_name: str = "",
        context: Optional[dict] = None,
    ) -> Optional[ErrorRecord]:
        """从已有的 error dict 创建错误记录（兼容 Skill 返回格式）"""
        record = self.error_logger.log_error_dict({
            **error_dict,
            "error_type": error_type.value if isinstance(error_type, ErrorType) else error_type,
            "agent_name": agent_name,
            "skill_name": skill_name,
        })
        return record

    def get_session_errors(self) -> list[ErrorRecord]:
        """获取当前会话的所有错误记录。"""
        return list(self._session_errors)

    def get_session_error_count(self) -> int:
        """获取当前会话的错误数量。"""
        return len(self._session_errors)

    def clear_session(self) -> None:
        """清除会话错误（新请求开始时调用）"""
        self._session_errors.clear()


# 全局单例
_collector: Optional[ErrorCollector] = None


def get_collector() -> ErrorCollector:
    """获取全局 ErrorCollector 单例。"""
    global _collector
    if _collector is None:
        _collector = ErrorCollector()
    return _collector


def reset_collector() -> None:
    """重置全局收集器（测试用）"""
    global _collector
    if _collector:
        _collector.clear_session()
    _collector = None
