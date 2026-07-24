# travel_agent/agents/hotel_agent.py
"""Hotel Agent — 酒店搜索"""

import json
from .base import BaseAgent, AgentResult


class HotelAgent(BaseAgent):
    name = "hotel"
    description = "酒店 Agent — 搜索和筛选目的地酒店"
    skill_names = ["hotel_search", "hotel_filter"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行酒店搜索任务。

        context 期望包含:
            - destination: 目的地城市
            - check_in / check_out: 入住/退房日期
            - area: 偏好的住宿区域
            - budget_per_night: 每晚酒店预算
        """
        destination = context.get("destination", "")
        check_in = context.get("check_in", "")
        check_out = context.get("check_out", "")
        area = context.get("area", "")
        budget_per_night = context.get("budget_per_night", 0)

        if not destination:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地参数")

        try:
            self.add_trace_event("hotel_start", {"destination": destination})

            # 搜索酒店
            search_result = await self.execute_skill(
                "hotel_search",
                {"destination": destination, "check_in": check_in, "check_out": check_out},
                context
            )

            # 如果有预算限制或区域偏好，进行筛选
            if (budget_per_night or area) and search_result:
                filter_result = await self.execute_skill(
                    "hotel_filter",
                    {
                        "hotels_data": json.dumps(search_result, ensure_ascii=False),
                        "max_price": budget_per_night,
                        "location_keyword": area,
                    },
                    context
                )
                hotels_data = filter_result.get("filtered", [])
            else:
                hotels_data = search_result.get("hotels", []) if isinstance(search_result, dict) else []

            self.logger.done("酒店搜索完成", {"destination": destination, "count": len(hotels_data), "hotels": hotels_data[:3] if hotels_data else []})
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={
                    "hotels": hotels_data,
                    "check_in": check_in,
                    "check_out": check_out,
                    "area": area,
                    "raw_search": search_result,
                },
                sources=["hotel_mcp"],
                reasoning=f"搜索了 {destination} 的酒店",
            )
        except Exception as e:
            return AgentResult(agent_name=self.name, success=False, error=str(e))
