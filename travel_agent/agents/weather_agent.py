# travel_agent/agents/weather_agent.py
"""Weather Agent — 按旅行日期匹配经过查询的天气预报。"""
from datetime import date, timedelta

from .base import BaseAgent, AgentResult


class WeatherAgent(BaseAgent):
    name = "weather"
    description = "天气 Agent — 多日预报及覆盖范围"
    skill_names = ["weather_forecast"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(
                agent_name=self.name, success=False, error="缺少目的地",
                metadata={"status": "unavailable", "source": "none", "covered_dates": []},
            )

        requested_dates = self._trip_dates(context)
        payload, provenance = await self.execute_lookup(
            "weather_forecast", {"city": dest, "days": context.get("days", 5)}, context,
        )
        by_date = {}
        forecasts = payload.get("forecasts") if isinstance(payload, dict) else None
        if provenance["source"] == "amap" and isinstance(forecasts, list):
            for forecast in forecasts:
                if not isinstance(forecast, dict):
                    continue
                try:
                    forecast_date = date.fromisoformat(forecast.get("date", "")).isoformat()
                except (TypeError, ValueError):
                    continue
                values = {
                    key: forecast[key] for key in ("dayweather", "nightweather", "daytemp", "nighttemp")
                    if isinstance(forecast.get(key), (str, int, float)) and forecast[key] != ""
                }
                if values:
                    by_date[forecast_date] = {"date": forecast_date, **values}
        dates = sorted(by_date) if requested_dates is None else requested_dates
        by_date = {day: by_date[day] for day in dates if day in by_date}
        missing_dates = [day for day in requested_dates or [] if day not in by_date]
        status = "partial" if by_date and missing_dates else "ok" if by_date else "unavailable"

        return AgentResult(
            agent_name=self.name,
            success=bool(by_date),
            data={
                "weather_forecast": {"city": dest, "forecasts": list(by_date.values())},
                "by_date": by_date,
                "missing_dates": missing_dates,
            },
            error=None if by_date else "暂无覆盖旅行日期的已核实预报",
            metadata={**provenance, "status": status, "covered_dates": list(by_date)},
            sources=["amap"] if provenance["source"] == "amap" else [],
        )

    @staticmethod
    def _trip_dates(context: dict) -> list[str] | None:
        start = context.get("check_in")
        end = context.get("check_out")
        if not start and not end and not context.get("dates"):
            return None
        if not start or not end:
            start, _, end = str(context.get("dates", "")).partition("~")
        try:
            first = date.fromisoformat(str(start).strip())
            last = date.fromisoformat(str(end).strip())
        except ValueError:
            return []
        return [(first + timedelta(days=offset)).isoformat() for offset in range((last - first).days + 1)]
