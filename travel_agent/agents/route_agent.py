# travel_agent/agents/route_agent.py
"""Route Agent — 航班查询 + 市内路线 + 时间安排（替代 TrafficAgent）"""

from .base import BaseAgent, AgentResult


class RouteAgent(BaseAgent):
    name = "route"
    description = "路线 Agent — 查询航班、城际和市内交通路线、时间安排"
    skill_names = ["flight_search", "city_route"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行路线查询任务。

        context 期望包含:
            - origin: 出发城市
            - destination: 目的地城市
            - date: 出发日期
            - route_type: "flight" 或 "city"
        """
        origin = context.get("origin", "")
        destination = context.get("destination", "")
        date = context.get("date", "")
        route_type = context.get("route_type", "flight")  # flight / city

        if not destination:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地参数")

        try:
            self.add_trace_event("route_start", {"route_type": route_type, "destination": destination})

            if route_type == "flight":
                if not origin:
                    return AgentResult(agent_name=self.name, success=False, error="缺少出发地")

                flight_result = await self.execute_skill(
                    "flight_search",
                    {"departure": origin, "arrival": destination, "outbound_date": date},
                    context
                )
                self.add_trace_event("flight_search_done")
                self.logger.done("航班搜索完成", {"route": f"{origin}→{destination}", "flights": flight_result})
                return AgentResult(
                    agent_name=self.name,
                    success=True,
                    data={"flights": flight_result, "type": "flight"},
                    sources=["flight_mcp", "amap_mcp"],
                    reasoning=f"查询了 {origin} → {destination} 的航班",
                )
            else:
                # 市内路线
                origin_point = context.get("origin_point", "机场")
                dest_point = context.get("dest_point", destination)

                route_result = await self.execute_skill(
                    "city_route",
                    {"origin": origin_point, "destination": dest_point, "city": destination},
                    context
                )
                self.add_trace_event("city_route_done")
                return AgentResult(
                    agent_name=self.name,
                    success=True,
                    data={"routes": route_result, "type": "city_route"},
                    sources=["amap_mcp"],
                    reasoning=f"规划了 {destination} 的市内路线",
                )
        except Exception as e:
            return AgentResult(agent_name=self.name, success=False, error=str(e))
