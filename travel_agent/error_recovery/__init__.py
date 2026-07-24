# error_recovery/__init__.py
"""Error Recovery Infrastructure — 错误收集、追踪、分析"""

import os
import sys
from typing import Optional

# 确保 logs 目录存在
_logs_dir = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "logs"
)
os.makedirs(os.path.join(_logs_dir, "errors"), exist_ok=True)
os.makedirs(os.path.join(_logs_dir, "traces"), exist_ok=True)

from .models import (
    ErrorType,
    StepType,
    StepStatus,
    ErrorRecord,
    TraceRecord,
    TraceStep,
    AgentExecutionRecord,
    AnalysisResult,
    RecoveryResult,
    RecoveryMemoryEntry,
)

from .collector import ErrorCollector, get_collector, reset_collector
from .logger import ErrorLogger, TraceLogger
from .trace_manager import (
    TraceManager,
    get_trace_manager,
    get_current_trace,
    add_trace_step,
    reset_trace,
)
from .analyzer import ErrorAnalyzer, get_analyzer
from .storage import (
    FileErrorStorage,
    FileTraceStorage,
)
from .error_memory import ErrorMemory, get_error_memory
from .retry_manager import RetryManager, get_retry_manager
from .recovery_reporter import RecoveryReporter, RecoveryReport, get_reporter

__all__ = [
    # 数据模型
    "ErrorType",
    "StepType",
    "StepStatus",
    "ErrorRecord",
    "TraceRecord",
    "TraceStep",
    "AgentExecutionRecord",
    "AnalysisResult",
    # 收集器
    "ErrorCollector",
    "get_collector",
    "reset_collector",
    # 日志
    "ErrorLogger",
    "TraceLogger",
    # 追踪
    "TraceManager",
    "get_trace_manager",
    "get_current_trace",
    "add_trace_step",
    "reset_trace",
    # 分析
    "ErrorAnalyzer",
    "get_analyzer",
    # 存储
    "FileErrorStorage",
    "FileTraceStorage",
    # 恢复
    "ErrorMemory",
    "get_error_memory",
    "RetryManager",
    "get_retry_manager",
    "RecoveryReporter",
    "RecoveryReport",
    "get_reporter",
    "RecoveryResult",
    "RecoveryMemoryEntry",
    "try_recover",
    "init_error_recovery",
]


def init_error_recovery() -> None:
    """初始化 Error Recovery 子系统（应用启动时调用）"""
    get_collector()
    get_trace_manager()
    get_analyzer()
    get_error_memory()
    get_retry_manager()
    get_reporter()
    print("[ErrorRecovery] 初始化完成 — 收集/追踪/分析/恢复已就绪", file=sys.stderr)


async def try_recover(
    skill_name: str,
    arguments: dict,
    context: dict,
    exception: Optional[Exception] = None,
    error_result: Optional[dict] = None,
) -> RecoveryResult:
    """尝试恢复一个 Skill 执行错误

    这是 RecoveryAgent 的编排入口。
    在 base.py 的 execute_skill() 中捕获异常或 error 返回时调用。

    Args:
        skill_name: 失败的 Skill 名称
        arguments: 原始调用参数
        context: 执行上下文
        exception: 捕获的异常（可选）
        error_result: Skill 返回的 error dict（可选）

    Returns:
        RecoveryResult
    """
    from ..skills.loader import get_loader as _get_skill_loader

    collector = get_collector()
    analyzer = get_analyzer()
    memory = get_error_memory()
    reporter = get_reporter()

    # 1. 收集器已记录错误 → 获取最新错误
    session_errors = collector.get_session_errors()
    if not session_errors:
        return RecoveryResult(error_id="", recovered=False, error="无错误记录")

    error_record = session_errors[-1]

    # 2. 查 error_memory — 相同错误是否已有成功策略
    error_hash = memory.hash_error(
        str(error_record.error_type) if hasattr(error_record.error_type, 'value')
        else error_record.error_type,
        error_record.exception_type,
        error_record.message,
    )
    cached = memory.lookup(error_hash)

    # 3. 分析错误
    analysis = analyzer.analyze(error_record)

    # 4. 分类
    from .recovery_agent.scripts.classify import execute as classify_fn
    classify_result = classify_fn(error_record.model_dump())

    if not classify_result.get("recoverable"):
        report = reporter.create_report(error_record, strategy="none", root_cause=classify_result.get("reason", ""), success=False)
        reporter.log(report)
        return RecoveryResult(error_id=error_record.error_id, recovered=False, error=classify_result.get("reason", "不可恢复"))

    # 5. 选择恢复策略
    from .recovery_agent.scripts.recover import execute as recover_fn
    recover_result = recover_fn(
        error_record.model_dump(),
        analysis.model_dump(),
        classify_result,
        dict(arguments),
        context,
    )

    strategy = recover_result.get("recovery_strategy")
    fixed_args = recover_result.get("fixed_arguments", arguments)
    root_cause = recover_result.get("root_cause", "")

    if not strategy:
        report = reporter.create_report(error_record, strategy="none", root_cause=root_cause, success=False)
        reporter.log(report)
        return RecoveryResult(error_id=error_record.error_id, recovered=False, error=root_cause)

    # 6. 如果只是重试且不需要修改参数，直接用 retry_manager
    if strategy == "retry":
        retry_mgr = get_retry_manager()
        # 重试 Skill 执行
        loader = _get_skill_loader()

        retry_result = await retry_mgr.retry(
            lambda: loader.execute(skill_name, arguments, context),
            error_hash=error_hash,
        )

        recovered = retry_result["success"]
        report = reporter.create_report(
            error_record, strategy=strategy, root_cause=root_cause,
            retry_count=retry_result["attempts"] - 1, success=recovered,
            result_summary=str(retry_result.get("result", ""))[:200],
        )
        reporter.log(report)
        memory.remember(error_hash, strategy, recovered)
        return RecoveryResult(
            error_id=error_record.error_id, recovered=recovered,
            strategy=strategy, retry_count=retry_result["attempts"] - 1,
            fixed_arguments=arguments, result=retry_result.get("result"),
        )

    # 7. 用修复后的参数重试
    if fixed_args != arguments:
        retry_mgr = get_retry_manager()
        loader = _get_skill_loader()

        retry_result = await retry_mgr.retry(
            lambda: loader.execute(skill_name, fixed_args, context),
            error_hash=error_hash,
        )

        recovered = retry_result["success"]
        report = reporter.create_report(
            error_record, strategy=strategy, root_cause=root_cause,
            retry_count=retry_result["attempts"] - 1, success=recovered,
            result_summary=str(retry_result.get("result", ""))[:200],
        )
        reporter.log(report)
        memory.remember(error_hash, strategy, recovered)
        return RecoveryResult(
            error_id=error_record.error_id, recovered=recovered,
            strategy=strategy, retry_count=retry_result["attempts"] - 1,
            fixed_arguments=fixed_args, result=retry_result.get("result"),
        )

    report = reporter.create_report(error_record, strategy=strategy, root_cause=root_cause, success=False)
    reporter.log(report)
    return RecoveryResult(error_id=error_record.error_id, recovered=False, strategy=strategy, error="无法执行恢复")
