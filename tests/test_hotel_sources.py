import asyncio
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

import requests

from travel_agent.agents.hotel_agent import HotelAgent
from travel_agent.agents.planner import _hotel_data_note
from travel_agent.mcp_servers.hotel_server import search_hotels
from travel_agent.skills.loader import SkillLoader


TRIP = {
    "destination": "青岛",
    "check_in": "2026-12-06",
    "check_out": "2026-12-09",
    "travelers": 2,
    "area_preference": "测试广场",
}
HOTEL = {"name": "测试酒店", "location": "测试广场", "price": "¥400"}


class HotelProviderDiagnosticTests(TestCase):
    def test_success_status_with_no_results_logs_reason_and_redacts_request(self):
        response = Mock(status_code=200, ok=True, json=Mock(return_value={
            "error": "Google hasn't returned any results for this query. 南京市 测试商圈 token-for-test https://example.test/lookup",
        }))
        with (
            patch("travel_agent.mcp_servers.hotel_server.requests.get", return_value=response),
            patch("travel_agent.mcp_servers.hotel_server.SERPAPI_API_KEY", "token-for-test"),
            self.assertLogs("travel_agent.mcp_servers.hotel", level="INFO") as logs,
        ):
            result = search_hotels("南京市", "2026-12-09", "2026-12-12", area_preference="测试商圈")

        self.assertEqual(result["provider_error_code"], "serpapi_no_results")
        self.assertEqual(result["hotels"], [])
        self.assertNotIn("error", result)
        self.assertIn("has_area=True", logs.output[0])
        self.assertIn("hasn't returned any results", logs.output[0])
        for secret in ("南京市", "测试商圈", "token-for-test", "https://example.test"):
            self.assertNotIn(secret, logs.output[0])

    def test_safe_details_distinguish_upstream_failures(self):
        cases = (
            (400, {"error": "Invalid check_in_date (private provider payload)"}, "serpapi_check_in_date"),
            (429, {"error": "limit reached"}, "serpapi_quota_or_rate_limit"),
            (200, {"properties": "unexpected shape"}, "serpapi_invalid_response"),
        )
        for status, body, code in cases:
            with self.subTest(status=status):
                response = Mock(status_code=status, ok=status < 400, json=Mock(return_value=body))
                with patch("travel_agent.mcp_servers.hotel_server.requests.get", return_value=response):
                    result = search_hotels("南京市", "2026-12-09", "2026-12-12")
                self.assertEqual(result["provider_http_status"], status)
                self.assertEqual(result["provider_error_code"], code)
                self.assertNotIn("private provider payload", str(result))

    def test_network_failure_has_no_upstream_status(self):
        with patch("travel_agent.mcp_servers.hotel_server.requests.get", side_effect=requests.exceptions.ProxyError("private URL")):
            result = search_hotels("南京市", "2026-12-09", "2026-12-12")
        self.assertEqual(result["provider_error_code"], "serpapi_network_error")
        self.assertIsNone(result["provider_http_status"])
        self.assertNotIn("private URL", str(result))


class HotelSourceTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.timeouts = []
        self.cache = Mock()
        self.cache.get.return_value = None
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"hotels": [HOTEL]}),
        ))])
        self.llm = Mock(return_value=reply)
        self.enterContext(patch("travel_agent.memory.session_cache.get_session_cache", return_value=self.cache))
        self.enterContext(patch("travel_agent.llm.client.call_llm_json", self.llm))
        self.enterContext(patch("travel_agent.agents.hotel_agent.resolve_district", new=AsyncMock(
            return_value={"status": "not_found"},
        )))
        self.enterContext(patch("travel_agent.skills.loader.asyncio.wait_for", self.record_timeout))
        self.loader = SkillLoader()

    async def record_timeout(self, awaitable, *, timeout):
        self.timeouts.append(timeout)
        return await awaitable

    async def test_provider_no_results_does_not_fall_back_or_cache(self):
        call_tool = AsyncMock(return_value={
            "hotels": [], "count": 0, "provider_error_code": "serpapi_no_results", "cacheable": False,
        })
        manager = SimpleNamespace(call_tool=call_tool, connected_servers=("hotel",))

        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run("青岛住宿", TRIP)

        self.assertEqual(result.metadata["status"], "empty")
        self.assertEqual(result.metadata["source"], "serpapi")
        self.assertIn("暂无酒店候选", _hotel_data_note({"status": result.metadata, "data": result.data}))
        self.llm.assert_not_called()
        self.cache.set.assert_not_called()

    async def test_hotel_provider_timeout_survives_successful_model_fallback(self):
        call_tool = AsyncMock(side_effect=asyncio.TimeoutError)
        manager = SimpleNamespace(call_tool=call_tool, connected_servers=("hotel",))

        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run("青岛住宿", TRIP)

        self.assertEqual(self.timeouts, [18])
        self.assertTrue(result.success)
        self.assertEqual(result.metadata["skill"], "hotel_search")
        self.assertEqual(result.metadata["status"], "partial")
        self.assertEqual(result.metadata["source"], "llm")
        self.assertEqual(result.metadata["fallback_reason"], "provider_timeout")
        self.assertFalse(result.metadata["verified"])
        self.assertNotIn("filter_skill", result.metadata)
        self.assertNotIn("price", result.data["hotels"][0])
        self.assertIn("模型降级建议", _hotel_data_note({"status": result.metadata, "data": result.data}))
        self.llm.assert_called_once()
        self.cache.set.assert_not_called()

    async def test_hotel_provider_success_has_no_fallback_reason(self):
        call_tool = AsyncMock(side_effect=[{"hotels": [HOTEL]}, {"filtered": [HOTEL], "count": 1}])
        manager = SimpleNamespace(call_tool=call_tool, connected_servers=("hotel",))

        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run("青岛住宿", TRIP)

        self.assertEqual(self.timeouts, [18])
        self.assertEqual(result.metadata["status"], "ok")
        self.assertEqual(result.metadata["source"], "serpapi")
        self.assertTrue(result.metadata["verified"])
        self.assertIsNone(result.metadata.get("fallback_reason"))
        self.assertEqual(result.metadata["filter_skill"], "hotel_filter")
        self.assertEqual(result.data["hotels"], [HOTEL])
        self.assertEqual([call.args[1] for call in call_tool.await_args_list], ["search_hotels", "filter_hotels"])
        self.llm.assert_not_called()

    async def test_verified_search_with_no_area_match_keeps_provider_source(self):
        call_tool = AsyncMock(side_effect=[{"hotels": [HOTEL]}, {"filtered": [], "count": 0}])
        manager = SimpleNamespace(call_tool=call_tool, connected_servers=("hotel",))

        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run("青岛住宿", TRIP)

        self.assertEqual(result.metadata["status"], "empty")
        self.assertEqual(result.metadata["source"], "serpapi")
        self.assertEqual(result.metadata["filter_skill"], "hotel_filter")
        self.assertIn("筛选后暂无匹配", _hotel_data_note({"status": result.metadata, "data": result.data}))
        self.llm.assert_not_called()

    async def test_missing_hotel_provider_is_distinguished_from_timeout(self):
        call_tool = AsyncMock()
        manager = SimpleNamespace(call_tool=call_tool, connected_servers=())

        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run("青岛住宿", TRIP)

        self.assertEqual(self.timeouts, [])
        self.assertEqual(result.metadata["source"], "llm")
        self.assertEqual(result.metadata["fallback_reason"], "provider_unavailable")
        call_tool.assert_not_awaited()
        self.llm.assert_called_once()
        system_prompt = self.llm.call_args.args[0][0]["content"]
        self.assertIn("省略实时价格、评分和库存", system_prompt)
        self.assertIn(self.loader.load_instruction("hotel_search"), system_prompt)
        self.assertIn(self.loader.load_reference("hotel_search").strip(), system_prompt)

    async def test_poi_skill_retains_default_provider_timeout(self):
        pois = {"pois": [{"name": "测试景点"}]}
        manager = SimpleNamespace(call_tool=AsyncMock(return_value=pois), connected_servers=("amap",))

        result = await self.loader.execute("poi_search", {"city": "青岛"}, {"mcp_manager": manager})

        self.assertEqual(self.timeouts, [2])
        self.assertEqual(result, pois)
        self.llm.assert_not_called()
