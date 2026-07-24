# error_recovery/logger.py
"""持久化日志 — 将 ErrorRecord / TraceRecord 写入文件"""

import traceback
from typing import Optional

from .models import ErrorRecord, TraceRecord, AgentExecutionRecord
from .storage import FileErrorStorage, FileTraceStorage


class ErrorLogger:
    """错误日志持久化器"""

    def __init__(self, storage: Optional[FileErrorStorage] = None):
        self.storage = storage or FileErrorStorage()

    def log_error(
        self,
        error_type: str,
        exception: Exception,
        agent_name: str = "",
        skill_name: str = "",
        tool_name: str = "",
        mcp_server: str = "",
        context: Optional[dict] = None,
    ) -> ErrorRecord:
        """记录一个错误到持久化存储"""
        tb = "".join(traceback.format_exception(type(exception), exception, exception.__traceback__))

        record = ErrorRecord(
            error_type=error_type,
            agent_name=agent_name,
            skill_name=skill_name,
            tool_name=tool_name,
            mcp_server=mcp_server,
            exception_type=type(exception).__name__,
            message=str(exception)[:2000],
            traceback=tb[:5000],
            context_snapshot=_safe_snapshot(context or {}),
        )

        # 持久化写入
        self.storage.save(record.model_dump())

        return record

    def log_error_dict(self, error_dict: dict) -> Optional[ErrorRecord]:
        """从现有的 error dict 创建记录（兼容 Skill 返回的 {"error": "..."}）"""
        message = error_dict.get("error", str(error_dict))
        record = ErrorRecord(
            error_type=error_dict.get("error_type", "skill_error"),
            agent_name=error_dict.get("agent_name", ""),
            skill_name=error_dict.get("skill_name", ""),
            message=message[:2000],
        )
        self.storage.save(record.model_dump())
        return record


class TraceLogger:
    """链路追踪持久化器"""

    def __init__(self, storage: FileTraceStorage = None):
        self.storage = storage or FileTraceStorage()

    def save_trace(self, record: TraceRecord) -> None:
        """保存完整追踪记录。"""
        self.storage.save(record.model_dump())

    def save_agent_execution(self, record: AgentExecutionRecord) -> None:
        """保存 Agent 执行记录。"""
        self.storage.save(record.model_dump())


def _safe_snapshot(context: dict, max_depth: int = 3, max_str_len: int = 500) -> dict:
    """安全截断上下文数据，防止过大"""
    result = {}
    for key, val in context.items():
        if isinstance(val, str):
            result[key] = val[:max_str_len]
        elif isinstance(val, (int, float, bool, type(None))):
            result[key] = val
        elif isinstance(val, dict) and max_depth > 0:
            result[key] = _safe_snapshot(val, max_depth - 1, max_str_len)
        elif isinstance(val, list) and max_depth > 0:
            result[key] = [
                (_safe_snapshot(v, max_depth - 1, max_str_len) if isinstance(v, dict) else str(v)[:max_str_len])
                for v in val[:10]  # 最多10个元素
            ]
        else:
            result[key] = str(val)[:max_str_len]
    return result
