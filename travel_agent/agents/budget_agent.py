# travel_agent/agents/budget_agent.py
"""Budget Agent — 预算汇总与优化"""

import json
from .base import BaseAgent, AgentResult


class BudgetAgent(BaseAgent):
    name = "budget"
    description = "预算 Agent — 汇总费用 + 提供优化建议"
    skill_names = ["budget_summary", "budget_optimize"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行预算汇总与优化任务。

        context 期望包含:
            - destination: 目的地
            - days: 天数
            - travelers: 人数
            - total_budget: 总预算
            - flight_data / hotel_data: 航班和酒店数据
        """
        destination = context.get("destination", "")
        days = context.get("days", 5)
        travelers = context.get("travelers", 1)
        total_budget = context.get("total_budget", 0)

        # 从其他 Agent 结果中提取费用
        flight_data = context.get("flight_data", {})
        hotel_data = context.get("hotel_data", {})

        # 提取实际费用
        flight_cost = 0
        if isinstance(flight_data, dict):
            flights = flight_data.get("flights", {})
            if isinstance(flights, dict):
                for f in (flights.get("flights") or []):
                    try:
                        price_str = str(f.get("price", "0")).replace("¥", "").replace(",", "")
                        flight_cost = max(flight_cost, float(price_str) if price_str != "未知" else 0)
                    except (ValueError, TypeError):
                        pass

        hotel_cost = 0
        if isinstance(hotel_data, dict):
            for h in (hotel_data.get("hotels") or []):
                try:
                    price_str = str(h.get("price", "0")).replace("¥", "").replace(",", "").replace("元", "")
                    hotel_cost = max(hotel_cost, float(price_str) if price_str != "未知" else 0)
                except (ValueError, TypeError):
                    pass

        if not hotel_cost:
            hotel_cost = 400 * days  # 默认每晚400

        try:
            self.add_trace_event("budget_start", {"destination": destination, "days": days})

            # 1. 预算汇总
            summary_result = await self.execute_skill(
                "budget_summary",
                {
                    "flight_cost": flight_cost if flight_cost else 3000,
                    "hotel_cost": hotel_cost,
                    "days": days,
                    "travelers": travelers,
                    "destination": destination,
                },
                context
            )

            # 2. 预算优化
            if total_budget > 0:
                optimize_result = await self.execute_skill(
                    "budget_optimize",
                    {
                        "budget_data": json.dumps(summary_result, ensure_ascii=False),
                        "total_budget": total_budget,
                        "preferences": context.get("preferences", ""),
                    },
                    context
                )
            else:
                optimize_result = None

            return AgentResult(
                agent_name=self.name,
                success=True,
                data={
                    "budget_summary": summary_result,
                    "optimization": optimize_result,
                },
                sources=["budget_mcp"],
                reasoning=f"汇总了 {destination} {days}天 {travelers}人 的预算",
            )
        except Exception as e:
            self.logger.error("预算汇总异常", e)
            return AgentResult(agent_name=self.name, success=False, error=str(e))
