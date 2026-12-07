# travel_agent/agents/attraction_agent.py
"""Attraction Agent — 景点/美食搜索（高德 POI → LLM 降级）"""
from .base import BaseAgent, AgentResult


class AttractionAgent(BaseAgent):
    name = "attraction"
    description = "景点 Agent — POI 搜索"

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(
                agent_name=self.name, success=False, error="缺少目的地",
                metadata={"status": "unavailable", "source": "none"},
            )

        interests = tuple(interest for interest in context.get("interests") or [] if isinstance(interest, str))
        poi_type = context.get("poi_type") or "景点"
        keywords = ", ".join(interests) or poi_type
        data, provenance = await self.execute_task(
            task, {"keywords": keywords, "city": dest, "types": poi_type}, context,
            result_key="pois", terms=(dest, poi_type, *interests),
        )

        return self.collection_result(data, provenance, "pois", f"搜索了{dest}{poi_type}：{keywords}")
