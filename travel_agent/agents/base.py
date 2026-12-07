# travel_agent/agents/base.py
"""Agent 基类 — 统一接口，渐进式加载 Skills（含日志）"""

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from ..schema.response import StandardResponse
from ..skills.loader import SkillLoader, SkillMeta, get_loader
from ..utils.logger import AgentLogger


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

    def to_standard_response(self) -> StandardResponse:
        """转为统一响应格式"""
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
    - 根据当前任务和所需结果发现可执行的 Skill
    - SkillLoader 按需加载 skill 的元数据、参考知识、脚本
    - 接收任务，调用 LLM + Skills 完成任务
    """

    name: str = "base"
    description: str = "基础 Agent"

    def __init__(self, llm_client=None, mcp_manager=None, skill_loader: SkillLoader = None):
        """初始化并存储 llm_client、mcp_manager 与 skill_loader，创建调用链追踪缓冲和 Agent 日志器。"""
        self.llm_client = llm_client
        self.mcp_manager = mcp_manager
        self.skill_loader = skill_loader if skill_loader is not None else get_loader()
        self._trace: list[dict] = []  # Agent 调用链追踪
        self.logger = AgentLogger(self.name)

    @abstractmethod
    async def run(self, task: str, context: dict) -> AgentResult:
        """执行 Agent 任务"""
        ...

    async def execute_skill(self, skill_name: str, arguments: dict, context: dict) -> Any:
        """加载或复用技能资源，编译并执行脚本。"""
        context = dict(context)
        if hasattr(self, 'tool_registry') and self.tool_registry:
            context.setdefault("tool_registry", self.tool_registry)
        context.setdefault("mcp_manager", self.mcp_manager)
        context.setdefault("llm_client", self.llm_client)

        t0 = time.time()
        self.logger.skill(f"执行 {skill_name}", args=arguments)
        try:
            result = await self.skill_loader.execute(skill_name, arguments, context)
        except Exception as e:
            self.logger.error(f"{skill_name} 异常", e)
            return {"error": f"Skill '{skill_name}' 异常: {str(e)}"}

        elapsed = f"{time.time() - t0:.2f}s"
        if isinstance(result, dict):
            self.logger.skill_result(skill_name, result, elapsed=elapsed)
        else:
            self.logger.skill_result(skill_name, str(result)[:200], elapsed=elapsed)
        return result

    async def execute_lookup(self, skill_name: str, arguments: dict, context: dict) -> tuple[Any, dict]:
        """查询结果保持原有格式，来源记录由本次调用独占。"""
        provenance = {"source": "none", "fetched_at": None, "retryable": False, "cached": False}
        data = await self.execute_skill(skill_name, arguments, {**context, "lookup_provenance": provenance})
        return data, provenance

    async def execute_task(
        self, task: str, arguments: dict, context: dict, *, result_key: str, terms: tuple[str, ...] = (),
    ) -> tuple[Any, dict]:
        """为当前任务动态选择、加载技能并记录执行来源。"""
        manager = context.get("mcp_manager", self.mcp_manager)
        connected = getattr(manager, "connected_servers", ())
        excluded = set()
        while True:
            candidates = self.skill_loader.discover(
                result_key, arguments, terms=(task, *terms), connected_servers=connected, exclude=excluded,
            )
            if not candidates:
                return {"error": f"暂无可用技能提供所需结果：{result_key}"}, {"source": "none", "verified": False}

            skill = await self._choose_skill(task, result_key, candidates, terms)
            if self.skill_loader.prepare_candidate(skill.skill_id):
                break
            excluded.add(skill.skill_id)

        self.add_trace_event("skill_selected", {"result_key": result_key, "skill": skill.skill_id})
        data, provenance = await self.execute_lookup(skill.skill_id, arguments, context)
        source = provenance["source"]
        provenance.update(
            skill=skill.skill_id,
            verified=source not in {"none", "llm"} and source in skill.mcp_dependencies,
        )
        return data, provenance

    async def _choose_skill(
        self, task: str, result_key: str, candidates: list[SkillMeta], terms: tuple[str, ...],
    ) -> SkillMeta:
        default = candidates[0]
        if len(candidates) == 1 or self.llm_client is None:
            return default

        from ..llm.client import call_llm_json

        choices = {skill.skill_id: skill for skill in candidates}
        messages = [
            {"role": "system", "content": '从候选技能中选出最适合当前旅行任务的一项。只返回 {"skill_id":"候选中的 ID"}。'},
            {"role": "user", "content": json.dumps({
                "task": task,
                "result_key": result_key,
                "terms": terms,
                "candidates": {key: skill.description for key, skill in choices.items()},
            }, ensure_ascii=False)},
        ]
        try:
            response = await asyncio.wait_for(asyncio.to_thread(call_llm_json, messages, temperature=0), timeout=10)
            selected = json.loads(response.choices[0].message.content)
            skill_id = selected.get("skill_id") if isinstance(selected, dict) else None
            if isinstance(skill_id, str) and skill_id in choices:
                return choices[skill_id]
        except Exception:
            pass
        return default

    def collection_result(self, data: Any, provenance: dict, list_key: str, reasoning: str) -> AgentResult:
        if (not isinstance(data, dict) or data.get("error")
                or not isinstance(data.get(list_key), list) or provenance["source"] == "none"):
            error = data.get("error") if isinstance(data, dict) else None
            return AgentResult(
                agent_name=self.name, success=False, data={list_key: []},
                error=error or "查询结果不可用", metadata={**provenance, "status": "unavailable"},
            )

        items = [item for item in data[list_key] if isinstance(item, dict) and item.get("name")]
        status = "empty" if not items else "partial" if provenance["source"] == "llm" else "ok"
        return AgentResult(
            agent_name=self.name, success=True, data={**data, list_key: items},
            metadata={**provenance, "status": status}, reasoning=reasoning,
            sources=[provenance["source"]],
        )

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
        """显示 Agent 名称。"""
        return f"Agent({self.name})"
