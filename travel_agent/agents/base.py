# travel_agent/agents/base.py
"""Agent 基类 — 统一接口，渐进式加载 Skills（含日志）"""

import time
import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from ..skills.loader import SkillLoader
from ..utils.logger import AgentLogger
from ..error_recovery import get_collector, add_trace_step, ErrorType


@dataclass
class AgentResult:
    """Agent 执行结果"""
    agent_name: str
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    reasoning: str = ""            # 决策理由
    sources: list[str] = field(default_factory=list)  # 数据来源

    def to_dict(self) -> dict:
        """将 AgentResult 转为字典。"""
        return {
            "agent": self.agent_name,
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "metadata": self.metadata,
            "reasoning": self.reasoning,
            "sources": self.sources,
        }

    def to_standard_response(self) -> "StandardResponse":
        """转为统一响应格式"""
        from ..schema.response import StandardResponse
        status = "success" if self.success else "failed"
        return StandardResponse(
            status=status,
            data=self.data,
            reasoning=self.reasoning,
            sources=self.sources or [self.agent_name],
            error=self.error if not self.success else None,
        )


class BaseAgent(ABC):
    """所有 Agent 的基类

    每个 Agent:
    - 声明自己使用哪些 skill（skill_names）
    - SkillLoader 按需加载 skill 的元数据、参考知识、脚本
    - 接收任务，调用 LLM + Skills 完成任务
    """

    name: str = "base"
    description: str = "基础 Agent"
    skill_names: list[str] = []  # 本 Agent 使用的 skill 名称列表

    def __init__(self, llm_client=None, mcp_manager=None, skill_loader: SkillLoader = None):
        self.llm_client = llm_client
        self.mcp_manager = mcp_manager
        self.skill_loader = skill_loader or SkillLoader()
        self._trace: list[dict] = []  # Agent 调用链追踪
        self.logger = AgentLogger(self.name)

    @abstractmethod
    async def run(self, task: str, context: dict) -> AgentResult:
        """执行 Agent 任务"""
        ...

    def get_tool_definitions(self) -> list[dict]:
        """渐进式披露 Level 2: 只加载本 Agent 所需 skill 的元数据 → 工具定义"""
        if not self.skill_names:
            return []
        return self.skill_loader.get_tool_definitions(self.skill_names)

    def get_reference(self) -> str:
        """渐进式披露 Level 3: 加载本 Agent 所需 skill 的参考知识 → 拼入系统提示词"""
        if not self.skill_names:
            return ""
        return self.skill_loader.get_reference_for_prompt(self.skill_names)

    async def execute_skill(self, skill_name: str, arguments: dict, context: dict) -> Any:
        """渐进式披露 Level 4-5: 加载脚本 → 编译 → 执行"""
        # 注入 tool_registry 到 context（如果初始化时提供了）
        if hasattr(self, 'tool_registry') and self.tool_registry:
            context.setdefault("tool_registry", self.tool_registry)
        context.setdefault("mcp_manager", self.mcp_manager)
        context.setdefault("llm_client", self.llm_client)

        t0 = time.time()
        self.logger.skill(f"执行 {skill_name}", args=arguments)
        add_trace_step("skill", skill_name, status="running")
        try:
            result = await self.skill_loader.execute(skill_name, arguments, context)
        except Exception as e:
            elapsed = f"{time.time() - t0:.2f}s"
            self.logger.error(f"{skill_name} 异常", e)
            add_trace_step("skill", skill_name, status="failed", error=str(e), elapsed_ms=(time.time() - t0) * 1000)
            get_collector().capture_error(e, error_type=ErrorType.SKILL_ERROR, agent_name=self.name, skill_name=skill_name)
            return {"error": f"Skill '{skill_name}' 异常: {str(e)}"}
        elapsed = f"{time.time() - t0:.2f}s"

        # 记录结果摘要；也检查返回是否包含 error
        if isinstance(result, dict):
            if "error" in result:
                add_trace_step("skill", skill_name, status="failed", error=result["error"], elapsed_ms=(time.time() - t0) * 1000)
                # 只在非 MCP 错误时记录（MCP 错误已由 manager 层记录）
                if "MCP Server" not in str(result.get("error", "")):
                    get_collector().capture_error_dict(result, error_type=ErrorType.SKILL_ERROR, agent_name=self.name, skill_name=skill_name)

                # 尝试恢复
                recovery = await self._try_recover_skill(skill_name, arguments, context, error_result=result)
                if recovery and recovery.recovered:
                    self.logger.info(f"{skill_name} 恢复成功 (策略: {recovery.strategy})")
                    add_trace_step("skill", skill_name, status="success", elapsed_ms=(time.time() - t0) * 1000,
                                   metadata={"recovered": True, "strategy": recovery.strategy})
                    return recovery.result if recovery.result is not None else result
            else:
                add_trace_step("skill", skill_name, status="success", elapsed_ms=(time.time() - t0) * 1000)
            self.logger.skill_result(skill_name, result, elapsed=elapsed)
        else:
            add_trace_step("skill", skill_name, status="success", elapsed_ms=(time.time() - t0) * 1000)
            self.logger.skill_result(skill_name, str(result)[:200], elapsed=elapsed)

        return result

    async def _try_recover_skill(self, skill_name: str, arguments: dict, context: dict,
                                  exception: Optional[Exception] = None, error_result: Optional[dict] = None) -> Optional[Any]:
        """调用 RecoveryAgent 尝试恢复"""
        try:
            from ..error_recovery import try_recover
            return await try_recover(skill_name, arguments, context, exception, error_result)
        except Exception:
            return None  # 恢复本身失败不影响主流程

    def add_trace(self, step: dict) -> None:
        """添加追踪记录"""
        step.setdefault("timestamp", time.time())
        self._trace.append(step)

    def add_trace_event(self, event: str, detail: Optional[dict] = None) -> None:
        """添加一个追踪事件"""
        self.add_trace({"event": event, "detail": detail or {}, "timestamp": time.time()})

    def get_trace(self) -> list[dict]:
        """获取 Agent 调用链追踪"""
        return list(self._trace)

    def __repr__(self) -> str:
        return f"Agent({self.name}, skills={self.skill_names})"
