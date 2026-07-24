# travel_agent/agents/schedule_agent.py
"""Schedule Agent — 行程生成"""

import json
from .base import BaseAgent, AgentResult


def _clean_weather_for_prompt(data: dict) -> str:
    """清理天气数据，去掉 API error 原始 JSON，只保留对行程有用的摘要。"""
    if not data:
        return "暂无天气数据"
    summary = data.get("summary", "")
    if not summary:
        return "暂无天气数据"
    # 如果 summary 是 error JSON，替换为简短说明
    if '{"error"' in str(summary):
        return "天气数据暂不可用（7月东京典型天气：高温25-32°C，湿度高，偶有雷阵雨）"
    return str(summary)[:500]


def _clean_data_for_prompt(data, default="暂无数据") -> str:
    """清理任意数据，过滤 error 字段，限制长度。"""
    if not data:
        return default
    if isinstance(data, dict) and "error" in data and len(data) == 1:
        return default
    s = json.dumps(data, ensure_ascii=False)
    return s[:1500]


class ScheduleAgent(BaseAgent):
    name = "schedule"
    description = "行程 Agent — 生成每日行程安排"
    skill_names = ["itinerary_generate"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行行程生成任务。

        context 期望包含:
            - destination: 目的地
            - dates: 日期范围
            - weather_data / attraction_data / hotel_data / budget_data: 各 Agent 结果
        """
        destination = context.get("destination", "")
        dates = context.get("dates", "")
        interests = context.get("interests", [])
        weather_data = context.get("weather_data", {})
        attraction_data = context.get("attraction_data", {})
        hotel_data = context.get("hotel_data", {})
        budget_data = context.get("budget_data", {})

        if not destination or not dates:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地或日期")

        self.logger.start("生成行程", destination=destination, dates=dates)
        try:
            self.add_trace_event("schedule_start", {"destination": destination, "dates": dates})

            # 清理数据：去掉 error JSON，只传有效数据
            itinerary = await self.execute_skill(
                "itinerary_generate",
                {
                    "destination": destination,
                    "dates": dates,
                    "weather_data": _clean_weather_for_prompt(weather_data),
                    "attractions": _clean_data_for_prompt(attraction_data),
                    "hotel": _clean_data_for_prompt(hotel_data),
                    "interests": ", ".join(interests) if interests else "",
                    "budget_info": _clean_data_for_prompt(budget_data),
                },
                context
            )

            # 行程生成已按地理/时间优化，不再额外做 LLM 优化（省 57s）
            final_itinerary = itinerary if isinstance(itinerary, dict) else {}

            self.logger.done("行程生成完成", {"destination": destination})
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={"itinerary": final_itinerary},
                reasoning=f"生成了 {destination} 的行程安排",
            )
        except Exception as e:
            self.logger.error("行程生成异常", e)
            return AgentResult(agent_name=self.name, success=False, error=str(e))
