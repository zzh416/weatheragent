# travel_agent/agents/attraction_agent.py
"""Attraction Agent — 景点/美食搜索"""

from .base import BaseAgent, AgentResult


class AttractionAgent(BaseAgent):
    name = "attraction"
    description = "景点美食 Agent — 搜索目的地景点、美食、购物地点"
    skill_names = ["poi_search", "poi_detail", "nearby_search"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行景点搜索任务。

        context 期望包含:
            - destination: 目的地城市
            - interests: 兴趣标签列表
            - center: 搜索中心点
        """
        destination = context.get("destination", "")
        interests = context.get("interests", [])
        center = context.get("center", destination)

        if not destination:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地参数")

        interests_str = ", ".join(interests) if interests else "热门景点"

        try:
            self.add_trace_event("attraction_start", {"destination": destination, "interests": interests_str})

            # 直接调用 POI 搜索 Skill
            poi_result = await self.execute_skill(
                "poi_search",
                {"keywords": interests_str, "city": destination},
                context
            )

            self.add_trace_event("poi_search_done")

            attractions_count = 0
            if isinstance(poi_result, dict):
                attractions_count = len(poi_result.get("pois", []))
            self.logger.done("景点搜索完成", {"destination": destination, "count": attractions_count, "pois": poi_result})
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={
                    "attractions": poi_result.get("pois", []) if isinstance(poi_result, dict) else [],
                    "interests": interests,
                    "center": center,
                    "raw": poi_result,
                },
                sources=["amap_mcp"],
                reasoning=f"搜索了 {destination} 的 {interests_str} 相关地点",
            )
        except Exception as e:
            return AgentResult(agent_name=self.name, success=False, error=str(e))
