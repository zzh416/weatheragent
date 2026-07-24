# error_recovery/trace_manager.py
"""执行链路追踪 — 记录 Agent→Skill→MCP→LLM 完整调用链"""

import time
import uuid
import contextvars
from contextlib import asynccontextmanager
from typing import Optional

from .models import TraceRecord, TraceStep, StepType, StepStatus, AgentExecutionRecord
from .logger import TraceLogger


# 使用 contextvars 实现协程安全的上下文传递
_current_trace: contextvars.ContextVar[Optional[TraceRecord]] = contextvars.ContextVar(
    "_current_trace", default=None
)


class TraceManager:
    """执行链路追踪管理器

    用法:
        manager = TraceManager()
        async with manager.trace(session_id="abc", task="查询天气") as trace:
            trace.add_step("skill", "weather_query", status="running")
            ...
            trace.add_step("skill", "weather_query", status="success", elapsed_ms=1234)
    """

    def __init__(self, trace_logger: TraceLogger = None):
        self.trace_logger = trace_logger or TraceLogger()
        self._traces: dict[str, TraceRecord] = {}

    @asynccontextmanager
    async def trace(self, session_id: str = "", task_summary: str = ""):
        """开始一个追踪上下文"""
        session_id = session_id or uuid.uuid4().hex[:8]
        record = TraceRecord(
            session_id=session_id,
            task_summary=task_summary[:200],
        )
        token = _current_trace.set(record)
        self._traces[session_id] = record

        try:
            yield record
        finally:
            _current_trace.reset(token)
            record.finished_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            record.total_elapsed_ms = record.steps[-1].elapsed_ms if record.steps else 0

            # 确定最终状态
            if any(s.status == StepStatus.FAILED for s in record.steps):
                record.status = StepStatus.FAILED
            elif all(s.status == StepStatus.SUCCESS for s in record.steps if s.status != StepStatus.RUNNING):
                record.status = StepStatus.SUCCESS

            # 持久化
            self.trace_logger.save_trace(record)

    def get_current_trace(self) -> Optional[TraceRecord]:
        """获取当前协程的追踪记录"""
        return _current_trace.get()

    def add_step(
        self,
        type: str,
        name: str,
        status: str = "running",
        elapsed_ms: float = 0,
        error: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        """向当前追踪添加一步。"""
        trace = self.get_current_trace()
        if trace is None:
            return

        step = TraceStep(
            seq=len(trace.steps) + 1,
            type=type,
            name=name,
            status=status,
            elapsed_ms=elapsed_ms,
            error=error,
            metadata=metadata or {},
        )
        trace.steps.append(step)

        if status == "failed":
            trace.error_count += 1

    def step_context(self, type: str, name: str):
        """返回一个用于记录单步耗时的上下文管理器（同步版本）

        用法:
            with trace.step_context("skill", "weather_query") as ctx:
                result = do_something()
                ctx["status"] = "success"
        """
        return _StepContext(self, type, name)

    def record_agent_execution(
        self,
        agent_name: str,
        task: str,
        success: bool,
        elapsed_ms: float,
        result_summary: str = "",
    ) -> None:
        """记录 Agent 执行摘要。"""
        trace = self.get_current_trace()
        trace_id = trace.trace_id if trace else ""

        record = AgentExecutionRecord(
            agent_name=agent_name,
            task=task[:200],
            trace_id=trace_id,
            total_elapsed_ms=elapsed_ms,
            success=success,
            result_summary=result_summary[:500] if result_summary else None,
        )
        self.trace_logger.save_agent_execution(record)


class _StepContext:
    """单步追踪上下文管理器"""

    def __init__(self, manager: TraceManager, step_type: str, name: str):
        self.manager = manager
        self.step_type = step_type
        self.name = name
        self._start = 0.0

    def __enter__(self):
        self._start = time.time()
        self.manager.add_step(self.step_type, self.name, status="running")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        elapsed = (time.time() - self._start) * 1000
        if exc_type:
            self.manager.add_step(
                self.step_type, self.name,
                status="failed",
                elapsed_ms=elapsed,
                error=str(exc_val) if exc_val else "",
            )
        else:
            self.manager.add_step(
                self.step_type, self.name,
                status="success",
                elapsed_ms=elapsed,
            )
        return False  # 不吞异常


# 全局单例
_manager: Optional[TraceManager] = None


def get_trace_manager() -> TraceManager:
    """获取全局 TraceManager 单例。"""
    global _manager
    if _manager is None:
        _manager = TraceManager()
    return _manager


def get_current_trace() -> Optional[TraceRecord]:
    """快捷方法：获取当前协程的追踪"""
    return _current_trace.get()


def add_trace_step(type: str, name: str, status: str = "running", **kwargs) -> None:
    """快捷方法：添加一步追踪。"""
    mgr = get_trace_manager()
    mgr.add_step(type, name, status, **kwargs)


def reset_trace() -> None:
    """重置全局追踪器（测试用）。"""
    global _manager
    _manager = None
