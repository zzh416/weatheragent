from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from travel_agent.agents.weather_agent import WeatherAgent


class WeatherSourceTests(IsolatedAsyncioTestCase):
    async def test_provider_data_is_limited_to_the_requested_dates(self):
        call_tool = AsyncMock(return_value={"forecasts": [
            {"date": "2026-12-02", "dayweather": "晴", "daytemp": "15"},
            {"date": "2026-12-03", "dayweather": "雨", "daytemp": "11"},
            {"date": "2026-12-04", "dayweather": "阴", "daytemp": "10"},
        ]})
        cache = Mock()
        cache.get.return_value = None
        agent = WeatherAgent(mcp_manager=SimpleNamespace(call_tool=call_tool))

        with patch("travel_agent.memory.session_cache.get_session_cache", return_value=cache):
            result = await agent.run("杭州天气", trip_context())

        call_tool.assert_awaited_once_with("amap", "maps_weather", {"city": "杭州"})
        self.assertTrue(result.success)
        self.assertEqual(result.metadata["status"], "partial")
        self.assertEqual(result.metadata["source"], "amap")
        self.assertEqual(result.metadata["covered_dates"], ["2026-12-03", "2026-12-04"])
        self.assertEqual(result.data["missing_dates"], ["2026-12-05"])
        self.assertEqual(result.data["by_date"]["2026-12-03"]["dayweather"], "雨")
        self.assertNotIn("2026-12-02", result.data["by_date"])

    async def test_unavailable_provider_does_not_generate_fallback_temperatures(self):
        call_tool = AsyncMock(return_value={"error": "地图服务不可用"})
        cache = Mock()
        cache.get.return_value = None
        agent = WeatherAgent(mcp_manager=SimpleNamespace(call_tool=call_tool))

        with (
            patch("travel_agent.memory.session_cache.get_session_cache", return_value=cache),
            patch("travel_agent.llm.client.call_llm_json") as llm,
        ):
            result = await agent.run("杭州天气", trip_context())

        llm.assert_not_called()
        self.assertFalse(result.success)
        self.assertEqual(result.metadata["status"], "unavailable")
        self.assertEqual(result.data["by_date"], {})
        self.assertEqual(result.data["missing_dates"], ["2026-12-03", "2026-12-04", "2026-12-05"])


def trip_context():
    return {
        "destination": "杭州", "check_in": "2026-12-03", "check_out": "2026-12-05", "days": 3,
    }
