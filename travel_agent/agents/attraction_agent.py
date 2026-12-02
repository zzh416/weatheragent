# travel_agent/agents/attraction_agent.py
"""Attraction Agent — 景点/美食搜索（高德 POI → LLM 降级）"""
from .base import BaseAgent, AgentResult


class AttractionAgent(BaseAgent):
    name = "attraction"
    description = "景点 Agent — POI 搜索"
    skill_names = ["poi_search"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(
                agent_name=self.name, success=False, error="缺少目的地",
                metadata={"status": "unavailable", "source": "none"},
            )

        keywords = ", ".join(context.get("interests", [])) if context.get("interests") else "景点"
        data, provenance = await self.execute_lookup("poi_search", {
            "keywords": keywords, "city": dest, "types": "景点"
        }, context)

        return self.collection_result(data, provenance, "pois", f"搜索了{dest}景点：{keywords}")
