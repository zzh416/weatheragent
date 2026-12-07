# travel_agent/agents/weather_agent.py
"""Weather Agent — 按旅行日期匹配经过查询的天气预报。"""
from datetime import date, datetime, timedelta, timezone

from ..config import WEATHER_FORECAST_DAYS
from .base import BaseAgent, AgentResult


def _forecast_today(offset: object = None) -> date:
    seconds = offset if type(offset) is int and -86400 < offset < 86400 else 28800
    return datetime.now(timezone(timedelta(seconds=seconds))).date()


def _forecasts_by_date(forecasts, source: str) -> dict:
    result = {}
    for forecast in forecasts if isinstance(forecasts, list) else []:
        if not isinstance(forecast, dict):
            continue
        try:
            day = date.fromisoformat(forecast.get("date", "")).isoformat()
        except (TypeError, ValueError):
            continue
        fields = ("dayweather", "nightweather", "daytemp", "nighttemp", "weather", "temp_high", "temp_low")
        values = {
            key: forecast[key] for key in fields
            if type(forecast.get(key)) in (str, int, float) and forecast[key] != ""
        }
        if values:
            result[day] = {"date": day, **values, "source": source}
    return result


class WeatherAgent(BaseAgent):
    name = "weather"
    description = "天气 Agent — 多日预报及覆盖范围"

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(
                agent_name=self.name, success=False, error="缺少目的地",
                metadata={"status": "unavailable", "source": "none", "covered_dates": []},
            )

        requested_dates = self._trip_dates(context)
        city = context.get("destination_label") or dest
        payload, provenance = await self.execute_task(
            task, {"city": city, "days": WEATHER_FORECAST_DAYS}, context, result_key="forecasts", terms=(dest,),
        )
        forecasts = payload.get("forecasts") if isinstance(payload, dict) else None
        source = provenance["source"]
        if source == "weather":
            source = "open_meteo"
        available = _forecasts_by_date(forecasts, source) if provenance["verified"] else {}

        today = _forecast_today(payload.get("utc_offset_seconds") if isinstance(payload, dict) else None)
        outlook_dates = [(today + timedelta(days=offset)).isoformat() for offset in range(WEATHER_FORECAST_DAYS)]

        dates = sorted(available) if requested_dates is None else requested_dates
        by_date = {day: available[day] for day in dates if day in available}
        outlook = {day: available[day] for day in outlook_dates if day in available}
        missing_dates = [day for day in requested_dates or [] if day not in available]
        outlook_missing = [day for day in outlook_dates if day not in outlook]
        has_forecasts = bool(outlook or by_date)
        sources = [source] if has_forecasts else []
        status = "unavailable" if not has_forecasts else "partial" if missing_dates or outlook_missing else "ok"

        return AgentResult(
            agent_name=self.name,
            success=has_forecasts,
            data={
                "weather_forecast": {"city": dest, "forecasts": list(by_date.values())},
                "by_date": by_date,
                "missing_dates": missing_dates,
                "outlook_by_date": outlook,
                "outlook_missing_dates": outlook_missing,
            },
            error=None if has_forecasts else "暂无已核实预报",
            metadata={
                **provenance,
                "status": status, "source": source if has_forecasts else "none",
                "sources": sources, "verified": has_forecasts,
                "covered_dates": list(by_date), "outlook_covered_dates": list(outlook),
                "retryable": bool(provenance.get("retryable")) and not has_forecasts,
            },
            sources=sources,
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
