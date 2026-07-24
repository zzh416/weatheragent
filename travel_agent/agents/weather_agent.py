# travel_agent/agents/weather_agent.py
"""Weather Agent — 天气查询"""

import json
from .base import BaseAgent, AgentResult


class WeatherAgent(BaseAgent):
    name = "weather"
    description = "天气查询 Agent — 提供目的地当前天气和多日预报"
    skill_names = ["weather_current", "weather_forecast"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行天气查询任务

        context 期望包含:
            - destination: 目的地城市
            - dates: 日期范围 "YYYY-MM-DD~YYYY-MM-DD"
        """
        destination = context.get("destination", "")
        dates = context.get("dates", "")

        if not destination:
            return AgentResult(agent_name=self.name, success=False, error="缺少目的地参数")

        import asyncio as _asyncio
        try:
            from ..llm.client import call_llm_with_tools

            self.add_trace_event("weather_start", {"destination": destination, "dates": dates})

            messages = [
                {"role": "system", "content": (
                    "你是天气查询助手。根据任务查询天气信息。\n"
                    "1. 先查当前天气 (weather_current)\n"
                    "2. 再查预报 (weather_forecast)\n"
                    "完成后返回结构化结果。"
                )},
                {"role": "user", "content": (
                    f"任务: {task}\n目的地: {destination}\n日期: {dates}\n"
                    f"请查询天气信息。"
                )},
            ]

            tools = self.get_tool_definitions()
            # 异步调用 LLM（避免阻塞事件循环）
            resp = await _asyncio.to_thread(call_llm_with_tools, messages, tools, 0.3)

            # 并行执行所有 tool calls（weather_current + weather_forecast 无依赖）
            results = {}
            if resp.choices[0].message.tool_calls:
                async def _call_skill(tc):
                    fn_name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        args = {}
                    result = await self.execute_skill(fn_name, args, context)
                    self.add_trace_event("skill_executed", {"skill": fn_name})
                    return fn_name, result

                gathered = await _asyncio.gather(
                    *[_call_skill(tc) for tc in resp.choices[0].message.tool_calls]
                )
                for fn_name, skill_result in gathered:
                    results[fn_name] = skill_result

            # 如果有结果，直接用结果总结（不搞第二轮 tool conversation，因为部分 provider 不支持）
            if results:
                summary_parts = []
                for fn_name, sr in results.items():
                    if isinstance(sr, dict):
                        summary_parts.append(json.dumps(sr, ensure_ascii=False))
                summary = "\n".join(summary_parts) if summary_parts else str(results)
            else:
                summary = "未获取到天气数据"

            self.logger.done("天气查询完成", {"destination": destination, "summary": summary[:200] if summary else ""})
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={"weather": results, "summary": summary},
                sources=["weather_mcp"],
                reasoning=f"查询了 {destination} 的天气信息",
            )

        except Exception as e:
            return AgentResult(agent_name=self.name, success=False, error=str(e))
