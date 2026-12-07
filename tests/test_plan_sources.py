from datetime import date, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from travel_agent.agents.planner import PlannerAgent
from travel_agent.agents.weather_agent import WeatherAgent


FORECAST_CLOCK = "travel_agent.agents.weather_agent._forecast_today"
FORECAST_TODAY = date(2026, 12, 2)


class WeatherSourceTests(IsolatedAsyncioTestCase):
    async def test_provider_data_is_limited_to_the_requested_dates(self):
        call_tool = AsyncMock(return_value={"forecasts": [
            {"date": "2026-12-02", "weather": "晴", "temp_high": 15},
            {"date": "2026-12-03", "weather": "雨", "temp_high": 11},
            {"date": "2026-12-04", "weather": "阴", "temp_high": 10},
        ]})
        context = {**trip_context(), "destination_label": "杭州，浙江省"}
        result = await self._run_forecast(context, call_tool)

        call_tool.assert_awaited_once_with("weather", "get_weather_forecast", {"city": "杭州，浙江省", "days": 10})
        self.assertTrue(result.success)
        self.assertEqual(result.metadata["status"], "partial")
        self.assertEqual(result.metadata["source"], "open_meteo")
        self.assertTrue(result.metadata["verified"])
        self.assertEqual(result.metadata["covered_dates"], ["2026-12-03", "2026-12-04"])
        self.assertEqual(result.data["missing_dates"], ["2026-12-05"])
        self.assertEqual(result.data["outlook_missing_dates"], forecast_dates()[3:])
        self.assertEqual(result.data["by_date"]["2026-12-03"]["weather"], "雨")
        self.assertNotIn("2026-12-02", result.data["by_date"])

    async def test_unavailable_provider_does_not_generate_fallback_temperatures(self):
        call_tool = AsyncMock(return_value={"error": "天气查询失败"})
        with patch("travel_agent.llm.client.call_llm_json") as llm:
            result = await self._run_forecast(trip_context(), call_tool)

        llm.assert_not_called()
        self.assertFalse(result.success)
        self.assertEqual(result.metadata["status"], "unavailable")
        self.assertEqual(result.data["by_date"], {})
        self.assertEqual(result.data["missing_dates"], ["2026-12-03", "2026-12-04", "2026-12-05"])

    async def test_ten_day_outlook_keeps_trip_weather_scoped_to_requested_dates(self):
        result = await self._run_forecast(trip_context())

        self.assertTrue(result.success, result.error)
        self.assertEqual(result.metadata["status"], "ok")
        self.assertEqual(result.metadata["skill"], "weather_forecast")
        self.assertTrue(result.metadata["verified"])
        self.assertEqual(result.metadata["source"], "open_meteo")
        self.assertEqual(result.metadata["sources"], ["open_meteo"])
        self.assertEqual(list(result.data["outlook_by_date"]), forecast_dates())
        self.assertEqual(result.metadata["covered_dates"], forecast_dates()[1:4])
        self.assertEqual(list(result.data["by_date"]), forecast_dates()[1:4])
        self.assertEqual(result.data["missing_dates"], [])
        self.assertEqual(result.data["by_date"]["2026-12-03"]["source"], "open_meteo")
        self.assertEqual(result.data["by_date"]["2026-12-03"]["weather"], "多云")
        self.assertEqual(result.data["by_date"]["2026-12-05"]["temp_high"], 14)

    async def test_outlook_uses_destination_utc_offset(self):
        call_tool = AsyncMock(return_value={"utc_offset_seconds": -18000, "forecasts": [
            {"date": "2026-12-01", "weather": "多云"},
        ]})
        result = await self._run_forecast(trip_context(), call_tool, today=date(2026, 12, 1), offset=-18000)

        self.assertIn("2026-12-01", result.data["outlook_by_date"])

    async def test_trip_dates_beyond_forecast_coverage_are_unavailable(self):
        context = {**trip_context(), "check_out": "2026-12-13", "days": 11}
        result = await self._run_forecast(context)

        self.assertEqual(result.metadata["status"], "partial")
        self.assertEqual(result.metadata["covered_dates"], forecast_dates()[1:])
        self.assertEqual(list(result.data["outlook_by_date"]), forecast_dates())
        self.assertEqual(result.data["missing_dates"], forecast_dates(12)[10:])
        self.assertIn("2026-12-11", result.data["by_date"])
        self.assertNotIn("2026-12-12", result.data["by_date"])

    async def test_rendered_weather_shows_the_outlook_beyond_the_trip(self):
        result = await self._run_forecast(trip_context())
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="模拟攻略正文"))])

        with patch("travel_agent.llm.client.call_llm", return_value=reply):
            answer = await PlannerAgent()._phase3_answer(
                "杭州三日游", {"destination": "杭州", "dates": "2026-12-03~2026-12-05", "days": 3},
                {"weather": result.data}, {},
            )

        weather_section = answer.removesuffix("模拟攻略正文")
        self.assertIn("未来 10 天预报", weather_section)
        for day in forecast_dates():
            with self.subTest(day=day):
                self.assertIn(day, weather_section)
        self.assertIn("多云", weather_section)
        self.assertIn("Open-Meteo", weather_section)

    async def _run_forecast(self, context, call_tool=None, *, today=FORECAST_TODAY, offset=None):
        if call_tool is None:
            call_tool = AsyncMock(return_value={"forecasts": [
                {"date": day, "weather": "多云", "temp_high": 14, "temp_low": 7}
                for day in forecast_dates()
            ]})
        connected_mcp = SimpleNamespace(call_tool=call_tool, connected_servers=("weather",))
        cache = Mock()
        cache.get.return_value = None

        with (
            patch("travel_agent.memory.session_cache.get_session_cache", return_value=cache),
            patch(FORECAST_CLOCK, return_value=today) as forecast_today,
        ):
            result = await WeatherAgent(mcp_manager=connected_mcp).run("杭州天气", context)
            forecast_today.assert_called_once_with(offset)
            return result


def forecast_dates(days=10):
    return [(FORECAST_TODAY + timedelta(days=offset)).isoformat() for offset in range(days)]


def trip_context():
    return {
        "destination": "杭州", "check_in": "2026-12-03", "check_out": "2026-12-05", "days": 3,
    }
