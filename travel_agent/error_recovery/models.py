# error_recovery/models.py
"""统一数据模型 — Pydantic v2"""

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ============================================================
# 错误类型枚举
# ============================================================
class ErrorType(str, Enum):
    AGENT_ERROR = "agent_error"       # Agent 运行时错误
    SKILL_ERROR = "skill_error"       # Skill 执行错误
    MCP_ERROR = "mcp_error"           # MCP Server 连接/调用错误
    TOOL_ERROR = "tool_error"         # Tool 调用错误
    LLM_ERROR = "llm_error"           # LLM API 调用错误
    PYTHON_ERROR = "python_error"     # 普通 Python 异常
    VALIDATION_ERROR = "validation_error"  # 数据校验错误
    TIMEOUT_ERROR = "timeout_error"   # 超时
    CANCELLED_ERROR = "cancelled_error"  # 任务取消
    UNKNOWN_ERROR = "unknown_error"   # 未知


# ============================================================
# 追踪步类型
# ============================================================
class StepType(str, Enum):
    AGENT = "agent"
    SKILL = "skill"
    REFERENCE = "reference"
    SCRIPT = "script"
    MCP = "mcp"
    TOOL = "tool"
    LLM = "llm"


class StepStatus(str, Enum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ============================================================
# 错误记录
# ============================================================
class ErrorRecord(BaseModel):
    error_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    error_type: ErrorType = ErrorType.UNKNOWN_ERROR
    agent_name: str = ""
    skill_name: str = ""
    tool_name: str = ""
    mcp_server: str = ""

    exception_type: str = ""
    message: str = ""
    traceback: str = ""

    # 发生错误时的上下文快照
    context_snapshot: dict = Field(default_factory=dict)

    # 分析结果（异步填充）
    analysis: Optional[dict] = None

    class Config:
        use_enum_values = True


# ============================================================
# 追踪记录
# ============================================================
class TraceStep(BaseModel):
    seq: int = 0
    type: StepType = StepType.AGENT
    name: str = ""
    status: StepStatus = StepStatus.RUNNING
    elapsed_ms: float = 0.0
    error: Optional[str] = None
    metadata: dict = Field(default_factory=dict)

    class Config:
        use_enum_values = True


class TraceRecord(BaseModel):
    trace_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    session_id: str = ""
    task_summary: str = ""
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None
    total_elapsed_ms: float = 0.0
    status: StepStatus = StepStatus.RUNNING
    steps: list[TraceStep] = Field(default_factory=list)

    error_count: int = 0
    errors: list[str] = Field(default_factory=list)  # error_id 列表

    class Config:
        use_enum_values = True


# ============================================================
# Agent 执行记录
# ============================================================
class AgentExecutionRecord(BaseModel):
    execution_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    agent_name: str = ""
    task: str = ""
    trace_id: str = ""
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None
    total_elapsed_ms: float = 0.0
    success: bool = False
    result_summary: Optional[str] = None
    error_ids: list[str] = Field(default_factory=list)


# ============================================================
# 分析结果
# ============================================================
class AnalysisResult(BaseModel):
    error_id: str = ""
    error_type: ErrorType = ErrorType.UNKNOWN_ERROR
    root_cause: str = ""
    suggestion: str = ""
    severity: str = "medium"  # low / medium / high / critical
    can_auto_fix: bool = False
    auto_fix_strategy: Optional[str] = None
    related_errors: list[str] = Field(default_factory=list)

    class Config:
        use_enum_values = True


# ============================================================
# 恢复结果（RecoveryAgent 产出）
# ============================================================
class RecoveryResult(BaseModel):
    error_id: str = ""
    recovered: bool = False
    strategy: str = ""
    retry_count: int = 0
    fixed_arguments: dict = Field(default_factory=dict)
    result: Any = None
    error: str = ""


class RecoveryMemoryEntry(BaseModel):
    error_hash: str = ""
    error_type: str = ""
    recovery_strategy: str = ""
    success_count: int = 0
    total_count: int = 0
    success_rate: float = 0.0
    last_seen: str = ""
