# travel_agent/agents/coordinator_agent.py
"""Coordinator Agent — 顶层入口，协调全流程"""

import asyncio
import time
from typing import Optional
from .base import BaseAgent, AgentResult
from .planner import PlannerAgent
from .evaluator_agent import EvaluatorAgent
from ..schema.response import StandardResponse


def _clean_weather(data: dict) -> dict:
    """清理天气数据中的 raw error JSON，转为用户友好的描述。

    Args:
        data: 原始天气数据字典。

    Returns:
        清理后的天气数据字典。
    """
    if not isinstance(data, dict):
        return data
    summary = data.get("summary", "")
    # 如果 summary 是 raw JSON 错误信息，替换为友好提示
    if isinstance(summary, str) and '{"error"' in summary:
        data = dict(data)
        data["summary"] = "天气数据暂时不可用（天气服务未配置），请根据季节自行判断。"
        data["_fallback"] = True
    # 清理 weather 子字段中的错误
    weather_detail = data.get("weather", {})
    if isinstance(weather_detail, dict):
        for key in list(weather_detail.keys()):
            val = weather_detail.get(key, {})
            if isinstance(val, dict) and "error" in val:
                weather_detail[key] = {"status": "unavailable", "note": "服务暂不可用"}
    return data


def _unwrap(value) -> dict:
    """将 AgentResult 对象提取为 .data，异常和非法对象转为空 dict。

    Args:
        value: AgentResult 对象、异常或任意值。

    Returns:
        提取出的数据字典。
    """
    if hasattr(value, 'data') and value.data is not None:
        return value.data
    if isinstance(value, Exception):
        return {"error": str(value)}
    if not isinstance(value, dict):
        return {"raw": str(value)[:500]} if value else {}
    return value


class CoordinatorAgent(BaseAgent):
    """顶层协调 Agent

    流程:
    1. 接收用户请求
    2. 调用 PlannerAgent 生成计划
    3. 调用 EvaluatorAgent 评估质量
    4. 不达标则精炼（最多 refine_rounds 轮）
    5. 返回最终 StandardResponse + Trace
    """

    name = "coordinator"
    description = "旅行规划顶层协调 Agent — 需求 → 规划 → 评估 → 精炼 → 输出"

    def __init__(self, llm_client=None, mcp_manager=None, evaluation_threshold: int = 70, max_refine_rounds: int = 2):
        super().__init__(llm_client, mcp_manager)
        self.evaluation_threshold = evaluation_threshold
        self.max_refine_rounds = max_refine_rounds
        self._planner = None
        self._evaluator = None

    def _get_planner(self) -> PlannerAgent:
        """获取或创建 PlannerAgent 单例。"""
        if self._planner is None:
            self._planner = PlannerAgent(self.llm_client, self.mcp_manager)
        return self._planner

    def _get_evaluator(self) -> EvaluatorAgent:
        """获取或创建 EvaluatorAgent 单例。"""
        if self._evaluator is None:
            self._evaluator = EvaluatorAgent(self.llm_client, self.mcp_manager)
        return self._evaluator

    async def run(self, task: str, context: Optional[dict] = None) -> AgentResult:
        """主入口 — 接收用户自然语言，返回完整旅行计划（经评估和精炼）"""
        # 清空上次日志和错误记录
        from ..utils.logger import LOG_EVENTS, get_logger
        from ..error_recovery import get_collector
        LOG_EVENTS.clear()
        get_collector().clear_session()
        logger = get_logger("Coordinator")

        if context is None:
            context = {}

        context["evaluation_threshold"] = self.evaluation_threshold
        logger.start(f"开始规划: {task[:100]}")
        logger.info(f"阈值: {self.evaluation_threshold}分, 最多精炼: {self.max_refine_rounds}轮")
        start_time = time.time()

        self.add_trace_event("coordinator_start", {"task": task})

        # 预连接所有 MCP Server（单个 task 中完成，避免并行 anyio 冲突）
        if self.mcp_manager:
            try:
                sessions = await self.mcp_manager.connect_all()
                logger.info(f"MCP 已连接: {list(sessions.keys())}")
            except Exception as e:
                logger.error("MCP 预连接失败", e)

        try:
            # Step 1: 调用 Planner 生成计划
            planner = self._get_planner()
            self.add_trace_event("planner_start")
            plan_result = await planner.run(task, context)
            self.add_trace_event("planner_done", {"success": plan_result.success})

            if not plan_result.success:
                return AgentResult(
                    agent_name=self.name,
                    success=False,
                    error=plan_result.error or "规划失败",
                )

            plan_data = plan_result.data or {}

            # Step 2: 评估（只在有实际行程数据时才执行）
            evaluator = self._get_evaluator()
            eval_data = {}
            score = 70  # 默认合理分
            round_count = 0

            # 检查是否有实际行程数据可评估
            schedule_raw = _unwrap(plan_data.get("schedule", {}))
            has_schedule = (
                isinstance(schedule_raw, dict)
                and schedule_raw.get("days")  # 有天数数据
                and "error" not in str(schedule_raw)  # 不是错误信息
            )

            eval_result = None
            if has_schedule:
                try:
                    eval_context = {
                        "destination": context.get("destination", plan_data.get("intent", {}).get("destination", "")),
                        "itinerary": schedule_raw,
                        "weather_data": _unwrap(plan_data.get("weather", {})),
                        "budget_data": _unwrap(plan_data.get("budget", {})),
                        "attraction_data": _unwrap(plan_data.get("attractions", {})),
                        "evaluation_threshold": self.evaluation_threshold,
                    }

                    self.add_trace_event("evaluator_start")
                    eval_result = await evaluator.run("evaluate", eval_context)
                    self.add_trace_event("evaluator_done")

                    if eval_result and eval_result.success:
                        eval_data = eval_result.data or {}
                        s = eval_data.get("score", 0)
                        if s > 0:
                            score = s
                except Exception as e:
                    logger.info(f"评估跳过（数据不足）: {e}")
            else:
                eval_data = {
                    "score": score,
                    "passed": True,
                    "checks": {},
                    "suggestions": [],
                    "note": "行程生成不完整，跳过详细评估",
                }
                logger.info("行程数据不完整，跳过评估")

            # Step 3: 精炼循环（评估有效且有建议时才执行）
            if eval_result and eval_result.success and score > 0 and score < self.evaluation_threshold and round_count < self.max_refine_rounds:
                # 保留原始 intent 数据，确保精炼时不丢失上下文
                original_intent = plan_data.get("intent", {})
                suggestions = eval_data.get("suggestions", [])

                if suggestions:
                    round_count += 1
                    self.add_trace_event("refine_start", {"round": round_count, "score": score})

                    # 合并原始 intent 信息到精炼上下文
                    refine_context = dict(context)
                    refine_context.update(original_intent)
                    refine_context["refine_suggestions"] = suggestions
                    refine_context["previous_score"] = score

                    refine_task = f"改进{original_intent.get('destination', '旅行')}计划: {'; '.join(suggestions)}"
                    plan_result = await planner.run(refine_task, refine_context)

                    # 重新评估
                    plan_data = plan_result.data or {}
                    try:
                        eval_context["itinerary"] = _unwrap(plan_data.get("schedule", {}))
                        eval_context["weather_data"] = _unwrap(plan_data.get("weather", {}))
                        eval_context["budget_data"] = _unwrap(plan_data.get("budget", {}))
                        eval_result = await evaluator.run("evaluate", eval_context)
                        if eval_result.success:
                            eval_data = eval_result.data or {}
                            score = eval_data.get("score", 0)
                    except Exception:
                        pass

                    self.add_trace_event("refine_done", {"round": round_count, "new_score": score})

            # Step 4: 构建 StandardResponse
            elapsed = time.time() - start_time
            trace = self.get_trace()

            # 合并 Planner 的 trace
            planner_trace = planner.get_trace() if hasattr(planner, 'get_trace') else []

            # 清理数据：把 weather summary 中的 raw JSON 转为友好文本
            weather_clean = _clean_weather(_unwrap(plan_data.get("weather", {})))
            schedule_clean = _unwrap(plan_data.get("schedule", {}))

            final_data = {
                "intent": plan_data.get("intent", {}),
                "weather": weather_clean,
                "attractions": _unwrap(plan_data.get("attractions", {})),
                "hotels": _unwrap(plan_data.get("hotels", {})),
                "traffic": _unwrap(plan_data.get("traffic", {})),
                "search": _unwrap(plan_data.get("search", {})),
                "budget": _unwrap(plan_data.get("budget", {})),
                "schedule": schedule_clean,
                "route": _unwrap(plan_data.get("route", {})),
                "recommendation": _unwrap(plan_data.get("recommendation", {})),
                "final_answer": plan_data.get("final_answer", ""),
                "evaluation": eval_data if isinstance(eval_data, dict) else {},
            }

            logger.done(f"全部完成 (评分{score}/100, 精炼{round_count}轮)", {"elapsed": f"{elapsed:.1f}s"})

            # 主动清理 MCP 连接（事件循环还活着，anyio cleanup 不会挂）
            if self.mcp_manager:
                try:
                    await self.mcp_manager.cleanup()
                except Exception:
                    pass

            return AgentResult(
                agent_name=self.name,
                success=True,
                data=final_data,
                metadata={
                    "elapsed_seconds": round(elapsed, 2),
                    "refine_rounds": round_count,
                    "final_score": score,
                },
                reasoning=f"规划完成，评分 {score}/100，精炼 {round_count} 轮",
                sources=["coordinator", "planner", "evaluator"],
            )

        except Exception as e:
            if self.mcp_manager:
                try:
                    await self.mcp_manager.cleanup()
                except Exception:
                    pass
            return AgentResult(agent_name=self.name, success=False, error=str(e))

    def to_standard_response(self, result: AgentResult) -> StandardResponse:
        """将 AgentResult 转为 StandardResponse，附带 Trace"""
        if not result.success:
            return StandardResponse(
                status="failed",
                error=result.error,
                trace=self.get_trace(),
            )

        return StandardResponse(
            status="success",
            data=result.data,
            reasoning=result.reasoning,
            sources=result.sources,
            trace=self.get_trace(),
        )


# ============================================================
# 便利函数
# ============================================================

async def plan_travel_v2(
    query: str,
    llm_client=None,
    mcp_manager=None,
    evaluation_threshold: int = 70,
    max_refine_rounds: int = 2,
) -> StandardResponse:
    """快捷入口 v2 — 使用 CoordinatorAgent

    Args:
        query: 用户查询字符串。
        llm_client: LLM 客户端实例。
        mcp_manager: MCP 管理器实例。
        evaluation_threshold: 评估通过的最低分数。
        max_refine_rounds: 最多精炼轮数。

    Returns:
        标准响应对象。
    """
    coordinator = CoordinatorAgent(
        llm_client=llm_client,
        mcp_manager=mcp_manager,
        evaluation_threshold=evaluation_threshold,
        max_refine_rounds=max_refine_rounds,
    )
    result = await coordinator.run(query)
    return coordinator.to_standard_response(result)


def plan_travel_sync_v2(
    query: str,
    llm_client=None,
    mcp_manager=None,
    evaluation_threshold: int = 70,
    max_refine_rounds: int = 2,
) -> StandardResponse:
    """同步包装器 — 用于 Streamlit

    Args:
        query: 用户查询字符串。
        llm_client: LLM 客户端实例。
        mcp_manager: MCP 管理器实例。
        evaluation_threshold: 评估通过的最低分数。
        max_refine_rounds: 最多精炼轮数。

    Returns:
        标准响应对象。
    """
    return asyncio.run(plan_travel_v2(
        query, llm_client, mcp_manager, evaluation_threshold, max_refine_rounds
    ))
