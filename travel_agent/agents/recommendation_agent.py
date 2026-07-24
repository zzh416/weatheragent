# travel_agent/agents/recommendation_agent.py
"""Recommendation Agent — 旅行建议（穿衣、文化、安全、打包清单）（并行执行）"""

import asyncio
from .base import BaseAgent, AgentResult


class RecommendationAgent(BaseAgent):
    name = "recommendation"
    description = "旅行建议 Agent — 穿衣指南、文化禁忌、安全提醒、打包清单"
    skill_names = ["knowledge_query"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行旅行建议查询任务（穿衣/文化/安全/打包）。

        context 期望包含:
            - destination: 目的地
            - dates: 日期
            - weather_data: 天气数据
        """
        destination = context.get("destination", "")
        dates = context.get("dates", "")
        weather_data = context.get("weather_data", {})

        if not destination:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地参数")

        queries = [
            f"{destination} 旅行穿衣指南 {dates}",
            f"{destination} 文化禁忌和礼仪",
            f"{destination} 安全注意事项",
            f"{destination} 旅行打包清单",
        ]

        try:
            self.add_trace_event("recommendation_start", {"destination": destination})

            # 并行执行所有查询
            async def run_query(q: str):
                return q, await self.execute_skill(
                    "knowledge_query",
                    {"topic": q, "extra_context": f"目的地: {destination}, 日期: {dates}"},
                    context
                )

            tasks = [run_query(q) for q in queries]
            gathered = await asyncio.gather(*tasks, return_exceptions=True)

            results = {}
            for item in gathered:
                if isinstance(item, Exception):
                    results["error"] = str(item)
                else:
                    q, r = item
                    results[q] = r

            # 如果有天气数据，可以给出更精准的穿衣建议
            clothing_advice = ""
            if isinstance(weather_data, dict):
                summary = weather_data.get("summary", "")
                if summary:
                    clothing_advice = f"基于天气: {summary}"

            return AgentResult(
                agent_name=self.name,
                success=True,
                data={
                    "recommendations": results,
                    "clothing_advice": clothing_advice,
                    "topics": ["穿衣指南", "文化禁忌", "安全提醒", "打包清单"],
                },
                sources=["llm_knowledge", "web_search_mcp"],
                reasoning=f"为 {destination} 提供了旅行建议（穿衣/文化/安全/打包）",
            )
        except Exception as e:
            return AgentResult(agent_name=self.name, success=False, error=str(e))
