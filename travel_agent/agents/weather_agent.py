# travel_agent/agents/weather_agent.py
"""Weather Agent — 天气查询（高德 API → LLM 降级）"""
from .base import BaseAgent, AgentResult


class WeatherAgent(BaseAgent):
    name = "weather"
    description = "天气 Agent — 当前天气 + 多日预报"
    skill_names = ["weather_current", "weather_forecast"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地")

        # 并行调当前天气 + 预报
        import asyncio
        results = {}
        async def _call(name, args):
            return name, await self.execute_skill(name, args, context)
        gathered = await asyncio.gather(
            _call("weather_current", {"city": dest}),
            _call("weather_forecast", {"city": dest, "days": context.get("days", 5)}),
        )
        for name, data in gathered:
            results[name] = data

        return AgentResult(agent_name=self.name, success=True, data=results,
                           reasoning=f"查询了{dest}天气")
