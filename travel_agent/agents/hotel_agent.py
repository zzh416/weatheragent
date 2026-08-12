# travel_agent/agents/hotel_agent.py
"""Hotel Agent — 酒店搜索（SerpAPI → LLM 降级）+ 条件筛选"""
from .base import BaseAgent, AgentResult


class HotelAgent(BaseAgent):
    name = "hotel"
    description = "酒店 Agent — 搜索 + 按预算/区域筛选"
    skill_names = ["hotel_search", "hotel_filter"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地")

        result = await self.execute_skill("hotel_search", {
            "destination": dest,
            "check_in": context.get("check_in", ""),
            "check_out": context.get("check_out", ""),
        }, context)

        # 条件筛选
        budget = context.get("budget_per_night", 0)
        area = context.get("area_preference", "")
        if (budget or area) and isinstance(result, dict) and "hotels" in result:
            result = await self.execute_skill("hotel_filter", {
                "hotels_data": str(result),
                "max_price": budget or None,
                "location_keyword": area or "",
            }, context)

        return AgentResult(agent_name=self.name, success=True, data=result or {},
                           reasoning=f"搜索了{dest}酒店", sources=["serpapi", "llm"])
