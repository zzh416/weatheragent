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
            return AgentResult(
                agent_name=self.name, success=False, error="缺少目的地",
                metadata={"status": "unavailable", "source": "none"},
            )

        data, provenance = await self.execute_lookup("hotel_search", {
            "destination": dest,
            "check_in": context.get("check_in", ""),
            "check_out": context.get("check_out", ""),
            "adults": context.get("travelers", 1),
        }, context)
        if provenance["source"] == "hotel":
            provenance["source"] = "serpapi"
        result = self.collection_result(data, provenance, "hotels", f"搜索了{dest}酒店")
        if not result.success or not result.data["hotels"]:
            return result
        if provenance["source"] == "llm":
            result.data["hotels"] = [
                {key: hotel[key] for key in ("name", "location", "type") if key in hotel}
                for hotel in result.data["hotels"]
            ]
            return result

        budget = context.get("budget_per_night") or 0
        area = context.get("area_preference", "")
        if budget or area:
            filtered = await self.execute_skill("hotel_filter", {
                "hotels_data": result.data["hotels"],
                "max_price": budget,
                "location_keyword": area,
            }, context)
            if isinstance(filtered, dict) and isinstance(filtered.get("filtered"), list) and not filtered.get("error"):
                result.data.update(filtered, hotels=filtered["filtered"])
                if not filtered["filtered"]:
                    result.metadata["status"] = "empty"

        return result
