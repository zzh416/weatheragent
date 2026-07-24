# travel_agent/agents/planner.py
"""Planner Agent — 需求分析 + 任务分解 + 并行调度 + 结果整合"""

import asyncio
import json
import time
from typing import Any

from .base import BaseAgent, AgentResult
from .weather_agent import WeatherAgent
from .attraction_agent import AttractionAgent
from .hotel_agent import HotelAgent
from .route_agent import RouteAgent
from .search_agent import SearchAgent
from .budget_agent import BudgetAgent
from .schedule_agent import ScheduleAgent
from .recommendation_agent import RecommendationAgent


def _weekday_cn(weekday: int) -> str:
    """将数字星期转换为中文星期名称。"""
    return ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][weekday]


class PlannerAgent(BaseAgent):
    """主控 Agent — 负责全链路编排

    流程：
    1. LLM 分析用户需求 → 提取意图参数
    2. 拆解子任务，标记依赖关系
    3. 并行调度 Weather + Attraction + Hotel + Traffic + Search
    4. 汇总结果 → Budget Agent → Schedule Agent
    5. 整合最终回答
    """

    name = "planner"
    description = "旅行规划主控 Agent"

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)
        # 子 Agent 注册表
        self._sub_agents = {}

    def _get_sub_agents(self) -> dict:
        """懒加载子 Agent，返回子 Agent 字典。"""
        if not self._sub_agents:
            self._sub_agents = {
                "weather": WeatherAgent(self.llm_client, self.mcp_manager),
                "attraction": AttractionAgent(self.llm_client, self.mcp_manager),
                "hotel": HotelAgent(self.llm_client, self.mcp_manager),
                "route": RouteAgent(self.llm_client, self.mcp_manager),
                "search": SearchAgent(self.llm_client, self.mcp_manager),
                "budget": BudgetAgent(self.llm_client, self.mcp_manager),
                "schedule": ScheduleAgent(self.llm_client, self.mcp_manager),
                "recommendation": RecommendationAgent(self.llm_client, self.mcp_manager),
            }
        return self._sub_agents

    async def run(self, task: str, context: dict = None) -> AgentResult:
        """主入口 — 接收用户自然语言，返回完整旅行计划"""
        if context is None:
            context = {}

        context["raw_query"] = task
        start_time = time.time()

        try:
            # Step 1: 需求分析
            intent = await self._analyze_intent(task)
            if "error" in intent:
                return AgentResult(agent_name=self.name, success=False, error=intent["error"])

            # 合并 intent 到 context
            context.update(intent)

            # Step 2: 并行调度第一波 (Weather + Attraction + Hotel + Traffic + Search)
            phase1_results = await self._execute_phase1(intent, context)

            # Step 3: 汇总 → Budget Agent
            budget_context = self._merge_phase1_results(context, phase1_results)
            budget_result = await self._execute_budget(budget_context)

            # Step 4: Schedule Agent
            schedule_context = self._merge_budget_result(budget_context, budget_result)
            schedule_result = await self._execute_schedule(schedule_context)

            # Step 5: 整合最终回答
            final_answer = await self._generate_final_response(
                task, intent, phase1_results, budget_result, schedule_result
            )

            elapsed = time.time() - start_time
            self.logger.done("规划完成", {"elapsed": f"{elapsed:.1f}s"})
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={
                    "intent": intent,
                    "weather": phase1_results.get("weather", {}),
                    "attractions": phase1_results.get("attraction", {}),
                    "hotels": phase1_results.get("hotel", {}),
                    "traffic": phase1_results.get("route", {}),
                    "route": phase1_results.get("route", {}),
                    "search": phase1_results.get("search", {}),
                    "recommendation": phase1_results.get("recommendation", {}),
                    "budget": budget_result,
                    "schedule": schedule_result,
                    "final_answer": final_answer,
                },
                metadata={"elapsed_seconds": round(elapsed, 2)},
            )

        except Exception as e:
            self.logger.error("规划异常", e)
            return AgentResult(agent_name=self.name, success=False, error=str(e))

    async def _analyze_intent(self, query: str) -> dict:
        """Step 1: LLM 需求分析 → 提取结构化参数"""
        self.logger.start("Step 1: 分析用户需求")
        from datetime import date as _date
        from ..llm.client import call_llm_json

        today = _date.today()
        system_prompt = (
            f"你是一个旅行需求分析专家。今天是 {today.year}年{today.month}月{today.day}日（{_weekday_cn(today.weekday())}）。"
            "从用户输入中提取旅行规划参数。如果用户未指定年份，默认为今年。\n\n"
            "返回 JSON 格式：\n"
            '{\n'
            '  "destination": "目标城市",\n'
            '  "origin": "出发城市（如有）",\n'
            '  "dates": "YYYY-MM-DD~YYYY-MM-DD",\n'
            '  "days": 天数(int),\n'
            '  "budget": 预算(int, CNY),\n'
            '  "travelers": 人数(int, 默认1),\n'
            '  "interests": ["兴趣标签"],\n'
            '  "area_preference": "偏好的住宿区域",\n'
            '  "budget_per_night": 每晚酒店预算(int),\n'
            '  "missing_info": ["缺少的关键信息"],\n'
            '  "search_queries": ["需要联网搜索的问题"]\n'
            '}\n\n'
            '如果缺少关键信息（目的地、日期），在 missing_info 中列出追问。'
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query},
        ]

        try:
            resp = call_llm_json(messages, temperature=0.3)
            intent = json.loads(resp.choices[0].message.content)

            # 补全默认值
            intent.setdefault("days", 5)
            intent.setdefault("travelers", 1)
            intent.setdefault("interests", [])
            intent.setdefault("search_queries", [])
            intent.setdefault("missing_info", [])

            # 日志记录提取的意图
            self.logger.done("需求分析完成", {
                "destination": intent.get("destination"),
                "dates": intent.get("dates"),
                "days": intent.get("days"),
                "budget": intent.get("budget"),
                "interests": intent.get("interests"),
            })

            # 生成默认搜索查询
            dest = intent.get("destination", "")
            if dest and not intent["search_queries"]:
                intent["search_queries"] = [
                    f"{dest}对中国游客签证政策",
                    f"{dest}消费水平",
                    f"{dest}旅行注意事项",
                ]

            # 从日期提取 check_in/check_out
            dates = intent.get("dates", "")
            if dates and "~" in dates:
                parts = dates.split("~")
                intent["check_in"] = parts[0].strip()
                intent["check_out"] = parts[1].strip() if len(parts) > 1 else ""

            return intent

        except Exception as e:
            return {"error": f"需求分析失败: {e}"}

    async def _execute_phase1(self, intent: dict, context: dict) -> dict[str, AgentResult]:
        """Step 2: 并行执行第一波 Agent"""
        self.logger.start("Step 2: 并行查询天气/景点/酒店/航班/搜索")
        agents = self._get_sub_agents()
        dest = intent.get("destination", "")
        dates = intent.get("dates", "")
        days = intent.get("days", 5)
        origin = intent.get("origin", "")

        # 构建各 Agent 的 context
        tasks = {}

        # Weather Agent
        if dest:
            tasks["weather"] = agents["weather"].run(
                f"查询{dest}天气",
                {"destination": dest, "dates": dates}
            )

        # Attraction Agent
        if dest:
            tasks["attraction"] = agents["attraction"].run(
                f"搜索{dest}景点美食",
                {
                    "destination": dest,
                    "interests": intent.get("interests", []),
                    "center": intent.get("area_preference", dest),
                }
            )

        # Hotel Agent
        if dest:
            tasks["hotel"] = agents["hotel"].run(
                f"搜索{dest}酒店",
                {
                    "destination": dest,
                    "check_in": intent.get("check_in", ""),
                    "check_out": intent.get("check_out", ""),
                    "area": intent.get("area_preference", ""),
                    "budget_per_night": intent.get("budget_per_night", 0),
                }
            )

        # Route Agent (如果有出发地)
        if origin and dest:
            tasks["route"] = agents["route"].run(
                f"查询{origin}到{dest}航班",
                {
                    "origin": origin,
                    "destination": dest,
                    "date": intent.get("check_in", ""),
                    "route_type": "flight",
                }
            )

        # Search Agent
        if intent.get("search_queries"):
            tasks["search"] = agents["search"].run(
                f"搜索{dest}相关信息",
                {
                    "queries": intent["search_queries"],
                    "destination": dest,
                }
            )

        # Recommendation Agent
        if dest:
            tasks["recommendation"] = agents["recommendation"].run(
                f"为{dest}提供旅行建议",
                {
                    "destination": dest,
                    "dates": dates,
                }
            )

        # 并行执行（每任务 60s 超时保底）
        results = {}

        async def _run_with_timeout(name, coro, timeout=60):
            try:
                return name, await asyncio.wait_for(coro, timeout=timeout)
            except asyncio.TimeoutError:
                self.logger.info(f"{name} 超时 ({timeout}s)，返回降级结果")
                return name, AgentResult(agent_name=name, success=False, error="执行超时")
            except Exception as e:
                return name, AgentResult(agent_name=name, success=False, error=str(e))

        if tasks:
            gathered = await asyncio.gather(
                *[_run_with_timeout(name, coro) for name, coro in tasks.items()],
                return_exceptions=True,
            )
            gathered = [r for _, r in gathered]
            for (name, _), result in zip(tasks.items(), gathered):
                if isinstance(result, Exception):
                    results[name] = AgentResult(agent_name=name, success=False, error=str(result))
                else:
                    results[name] = result

        # 汇总 Phase 1 结果摘要
        summary = {}
        for name, r in results.items():
            summary[name] = {"success": r.success}
            if r.success and r.data:
                summary[name]["data_keys"] = list(r.data.keys()) if isinstance(r.data, dict) else type(r.data).__name__
            elif not r.success:
                summary[name]["error"] = r.error
        self.logger.done("Phase 1 完成", summary)

        return results

    def _merge_phase1_results(self, context: dict, results: dict[str, AgentResult]) -> dict:
        """汇总第一波结果，合并到上下文中。"""
        merged = dict(context)

        for agent_name, result in results.items():
            if result.success and result.data:
                merged[f"{agent_name}_data"] = result.data

        return merged

    async def _execute_budget(self, context: dict) -> AgentResult:
        """Step 3: 执行预算汇总。"""
        self.logger.start("Step 3: 汇总预算")
        agents = self._get_sub_agents()

        budget_context = {
            "destination": context.get("destination", ""),
            "days": context.get("days", 5),
            "travelers": context.get("travelers", 1),
            "total_budget": context.get("budget", 0),
            "flight_data": context.get("route_data", context.get("traffic_data", {})),
            "hotel_data": context.get("hotel_data", {}),
            "preferences": ", ".join(context.get("interests", [])),
        }

        result = await agents["budget"].run("汇总预算", budget_context)
        if result.success and isinstance(result.data, dict):
            self.logger.done("预算汇总完成", result.data.get("budget_summary"))
        else:
            self.logger.error("预算汇总失败", result.error)
        return result

    def _merge_budget_result(self, context: dict, budget_result: AgentResult) -> dict:
        """合并预算结果到上下文中。"""
        merged = dict(context)
        if budget_result.success and budget_result.data:
            merged["budget_data"] = budget_result.data
        return merged

    async def _execute_schedule(self, context: dict) -> AgentResult:
        """Step 4: 执行行程生成。"""
        self.logger.start("Step 4: 生成每日行程")
        agents = self._get_sub_agents()

        schedule_context = {
            "destination": context.get("destination", ""),
            "dates": context.get("dates", ""),
            "interests": context.get("interests", []),
            "weather_data": context.get("weather_data", {}),
            "attraction_data": context.get("attraction_data", {}),
            "hotel_data": context.get("hotel_data", {}),
            "budget_data": context.get("budget_data", {}),
        }

        result = await agents["schedule"].run("生成行程", schedule_context)
        if result.success:
            self.logger.done("行程生成完成")
        else:
            self.logger.error("行程生成失败", result.error)
        return result

    async def _generate_final_response(
        self,
        query: str,
        intent: dict,
        phase1_results: dict,
        budget_result: AgentResult,
        schedule_result: AgentResult,
    ) -> str:
        """Step 5: 整合最终回答"""
        from ..llm.client import call_llm

        dest = intent.get("destination", "未知")
        origin = intent.get("origin", "")
        dates = intent.get("dates", "未知")
        days = intent.get("days", 5)
        budget = intent.get("budget", 0)
        interests = intent.get("interests", [])

        def _clean_for_prompt(data, max_chars=600):
            """安全提取数据，过滤 error，限制长度。"""
            if data is None:
                return "暂无数据"
            # 提取 AgentResult.data
            if hasattr(data, 'data') and data.data is not None:
                data = data.data
            if isinstance(data, dict):
                # 过滤纯 error 数据
                if "error" in data and len(data) <= 2:
                    return "暂无数据"
                # 递归清理子字段中的 error JSON
                cleaned = {}
                for k, v in data.items():
                    if isinstance(v, dict) and "error" in v and len(v) <= 2:
                        cleaned[k] = "暂无数据"
                    elif isinstance(v, str) and '{"error"' in v:
                        cleaned[k] = "暂无数据"
                    else:
                        cleaned[k] = v
                s = json.dumps(cleaned, ensure_ascii=False)
            elif isinstance(data, str):
                s = data
            else:
                s = str(data)
            return s[:max_chars]

        # 收集并压缩各数据源
        weather_text = _clean_for_prompt(phase1_results.get("weather"), 400)
        attraction_text = _clean_for_prompt(phase1_results.get("attraction"), 600)
        hotel_text = _clean_for_prompt(phase1_results.get("hotel"), 500)
        route_text = _clean_for_prompt(phase1_results.get("route"), 400)
        search_text = _clean_for_prompt(phase1_results.get("search"), 800)
        rec_text = _clean_for_prompt(phase1_results.get("recommendation"), 600)
        budget_text = _clean_for_prompt(budget_result, 500)
        schedule_text = _clean_for_prompt(schedule_result, 2000)

        user_prompt = (
            f"用户需求：{query}\n"
            f"出发地：{origin} | 目的地：{dest} | 日期：{dates} | {days}天 | 预算：{budget}元\n"
            f"兴趣爱好：{', '.join(interests)}\n\n"
            f"=== 天气 ===\n{weather_text}\n\n"
            f"=== 景点 ===\n{attraction_text}\n\n"
            f"=== 酒店 ===\n{hotel_text}\n\n"
            f"=== 交通 ===\n{route_text}\n\n"
            f"=== 搜索参考 ===\n{search_text}\n\n"
            f"=== 旅行建议 ===\n{rec_text}\n\n"
            f"=== 预算 ===\n{budget_text}\n\n"
            f"=== 行程草稿 ===\n{schedule_text}\n\n"
            f"请基于以上数据，生成一份简洁实用的{dest}{days}天旅行攻略。"
            f"用户偏好：{', '.join(interests)}。用 Markdown，直接给内容，不要反问。"
            f"数据缺失之处诚实说明即可，不超过 2000 字。"
        )

        # 硬限制 prompt 长度
        if len(user_prompt) > 4000:
            user_prompt = user_prompt[:4000] + "\n... (已截断)"

        try:
            resp = call_llm([
                {"role": "system", "content": "你是专业旅行规划师。请基于提供的真实数据生成旅行攻略。使用 Markdown 格式。不要输出问句或模板，直接给完整内容。"},
                {"role": "user", "content": user_prompt},
            ], temperature=0.3)
            return resp.choices[0].message.content
            return resp.choices[0].message.content
        except Exception as e:
            return f"旅行计划生成中遇到问题: {e}\n\n已收集的数据已就绪，请稍后重试。"


# ============================================================
# 便利函数：创建并运行 Planner
# ============================================================

async def plan_travel(query: str, llm_client=None, mcp_manager=None) -> AgentResult:
    """快捷入口 — 输入自然语言，返回完整旅行计划。

    Args:
        query: 用户查询字符串。
        llm_client: LLM 客户端实例。
        mcp_manager: MCP 管理器实例。

    Returns:
        Agent 执行结果。
    """
    planner = PlannerAgent(llm_client=llm_client, mcp_manager=mcp_manager)
    return await planner.run(query)


def plan_travel_sync(query: str, llm_client=None, mcp_manager=None) -> AgentResult:
    """同步包装器 — 用于 Streamlit。

    Args:
        query: 用户查询字符串。
        llm_client: LLM 客户端实例。
        mcp_manager: MCP 管理器实例。

    Returns:
        Agent 执行结果。
    """
    return asyncio.run(plan_travel(query, llm_client, mcp_manager))
