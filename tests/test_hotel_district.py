import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from travel_agent.agents.hotel_agent import HotelAgent
from travel_agent.skills.hotel_district import verify_hotel_districts
from travel_agent.skills.loader import SkillLoader


TRIP = {
    "destination": "青岛",
    "check_in": "2026-12-06",
    "check_out": "2026-12-09",
    "travelers": 2,
}
IN_DISTRICT = {
    "name": "区内住宿",
    "location": "香港中路",
    "nightly_price_amount": 320,
}
OUTSIDE_DISTRICT = {
    "name": "跨区住宿",
    "location": "毗邻市南区",
    "nightly_price_amount": 280,
}
UNVERIFIED = {
    "name": "地址待核验住宿",
    "location": "青岛",
    "nightly_price_amount": 350,
}


class HotelDistrictTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.resolve = self.enterContext(patch(
            "travel_agent.agents.hotel_agent.resolve_district",
            new_callable=AsyncMock,
        ))
        self.resolve.return_value = {"status": "resolved", "name": "市南区", "adcode": "370202"}
        self.verify = self.enterContext(patch(
            "travel_agent.agents.hotel_agent.verify_hotel_districts",
            new_callable=AsyncMock,
        ))
        cache = Mock()
        cache.get.return_value = None
        self.enterContext(patch("travel_agent.memory.session_cache.get_session_cache", return_value=cache))
        self.llm = self.enterContext(patch("travel_agent.llm.client.call_llm_json"))
        self.llm.side_effect = AssertionError("unexpected model request")
        self.loader = SkillLoader()

    async def run_with_provider(self, hotels, *, servers=("hotel", "amap"), **preferences):
        async def call_tool(server, tool, arguments):
            self.assertEqual(server, "hotel")
            if tool == "search_hotels":
                return {"hotels": hotels, "count": len(hotels)}
            self.assertEqual(tool, "filter_hotels")
            return {"error": "use local hotel filter"}

        provider = AsyncMock(side_effect=call_tool)
        manager = SimpleNamespace(call_tool=provider, connected_servers=servers)
        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run(
            "青岛住宿", {**TRIP, **preferences},
        )
        return result, provider

    @staticmethod
    def district_hotel(hotel, district, code):
        return {**hotel, "district": district, "adcode": code, "district_source": "amap"}

    async def test_resolved_district_uses_codes_and_separates_unknown_hotel(self):
        matched = self.district_hotel(IN_DISTRICT, "市南区", "370202")
        outside = self.district_hotel(OUTSIDE_DISTRICT, "市北区", "370203")
        self.verify.return_value = [matched, outside, UNVERIFIED]
        hotels = [IN_DISTRICT, OUTSIDE_DISTRICT, UNVERIFIED]

        result, provider = await self.run_with_provider(
            hotels, destination_label="青岛，山东省", area_preference="市南区",
        )

        self.assertEqual(provider.await_args_list[0].args[2]["area_preference"], "市南区")
        self.resolve.assert_awaited_once_with("青岛，山东省", "市南区")
        self.verify.assert_awaited_once_with(hotels, "青岛，山东省")
        self.assertEqual(result.data["hotels"], [matched])
        self.assertEqual(result.data["unverified_hotels"], [UNVERIFIED])
        self.assertEqual(result.metadata["source"], "serpapi")
        self.assertEqual(result.metadata["status"], "partial")
        self.assertEqual(result.metadata["district_filter"], {
            "status": "resolved",
            "name": "市南区",
            "adcode": "370202",
            "unverified_count": 1,
            "outside_count": 1,
        })
        self.llm.assert_not_called()

    async def test_resolved_district_with_only_outside_hotels_is_empty(self):
        self.verify.return_value = [self.district_hotel(OUTSIDE_DISTRICT, "市北区", "370203")]

        result, _ = await self.run_with_provider([OUTSIDE_DISTRICT], area_preference="市南区")

        self.assertEqual(result.data["hotels"], [])
        self.assertFalse(result.data.get("unverified_hotels"))
        self.assertEqual(result.metadata["status"], "empty")
        self.assertEqual(result.metadata["district_filter"]["outside_count"], 1)

    async def test_explicit_district_without_amap_leaves_provider_hotel_unverified(self):
        self.resolve.return_value = {"status": "unavailable"}
        apparent_match = {**UNVERIFIED, "location": "市南区"}

        result, _ = await self.run_with_provider(
            [apparent_match], servers=("hotel",), area_preference="市南区",
        )

        self.assertEqual(result.data["hotels"], [])
        self.assertEqual(result.data["unverified_hotels"], [apparent_match])
        self.assertEqual(result.metadata["source"], "serpapi")
        self.assertEqual(result.metadata["status"], "partial")
        self.assertEqual(result.metadata["district_filter"]["status"], "unavailable")
        self.assertEqual(result.metadata["district_filter"]["unverified_count"], 1)
        self.verify.assert_not_awaited()
        self.llm.assert_not_called()

    async def test_non_district_location_keeps_keyword_filter(self):
        self.resolve.return_value = {"status": "not_found"}
        near_station = {**IN_DISTRICT, "location": "步行可达青岛站"}

        result, provider = await self.run_with_provider(
            [near_station, OUTSIDE_DISTRICT], area_preference="青岛站",
        )

        self.assertEqual(result.data["hotels"], [near_station])
        self.assertEqual(result.metadata["filter_skill"], "hotel_filter")
        self.assertNotIn("district_filter", result.metadata)
        self.assertEqual(provider.await_args_list[1].args[2]["location_keyword"], "青岛站")
        self.verify.assert_not_awaited()
        self.llm.assert_not_called()

    async def test_no_area_preserves_provider_arguments_without_amap_calls(self):
        result, provider = await self.run_with_provider([IN_DISTRICT])

        provider.assert_awaited_once_with("hotel", "search_hotels", {
            "destination": "青岛",
            "check_in": "2026-12-06",
            "check_out": "2026-12-09",
            "adults": 2,
        })
        self.resolve.assert_not_awaited()
        self.verify.assert_not_awaited()
        self.assertEqual(result.data["hotels"], [IN_DISTRICT])

    async def test_budget_filters_unverified_hotel_options(self):
        over_budget = {**UNVERIFIED, "name": "超预算的待核验住宿", "nightly_price_amount": 650}
        self.verify.side_effect = lambda hotels, *_: hotels

        result, provider = await self.run_with_provider(
            [UNVERIFIED, over_budget], area_preference="市南区", budget_per_night=400,
        )

        filter_args = provider.await_args_list[1].args[2]
        self.assertEqual(filter_args["max_price"], 400)
        self.assertEqual(filter_args["location_keyword"], "")
        self.assertEqual(result.data["unverified_hotels"], [UNVERIFIED])
        self.assertEqual(result.metadata["district_filter"]["unverified_count"], 1)

    async def test_model_fallback_skips_district_lookup(self):
        fallback = {"name": "模型候选", "location": "青岛市南区", "type": "商务", "price": "¥300"}
        self.llm.side_effect = None
        self.llm.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"hotels": [fallback]}),
        ))])
        manager = SimpleNamespace(call_tool=AsyncMock(), connected_servers=("amap",))

        result = await HotelAgent(mcp_manager=manager, skill_loader=self.loader).run(
            "青岛住宿", {**TRIP, "area_preference": "市南区"},
        )

        self.assertEqual(result.data["hotels"], [{
            "name": "模型候选", "location": "青岛市南区", "type": "商务",
        }])
        self.assertNotIn("district_filter", result.metadata)
        self.assertEqual(result.metadata["source"], "llm")
        self.assertEqual(result.metadata["status"], "partial")
        self.assertFalse(result.metadata["verified"])
        self.llm.assert_called_once()
        self.resolve.assert_not_awaited()
        self.verify.assert_not_awaited()


class HotelDistrictGeocodingTests(IsolatedAsyncioTestCase):
    async def test_batch_conversion_checks_both_coordinates_for_each_hotel(self):
        first = {**IN_DISTRICT, "gps_coordinates": {"longitude": 120.33, "latitude": 36.06}}
        second = {**UNVERIFIED, "gps_coordinates": {"longitude": 120.38, "latitude": 36.07}}
        districts = {
            "120.330000,36.060000": ("市南区", "370202"),
            "120.334000,36.059000": ("市南区", "370202"),
            "120.380000,36.070000": ("市北区", "370203"),
            "120.384000,36.069000": ("市南区", "370202"),
        }

        def get_amap(path, params):
            if path == "assistant/coordinate/convert":
                self.assertEqual(params, {
                    "locations": "120.330000,36.060000|120.380000,36.070000",
                    "coordsys": "gps",
                })
                return {"status": "1", "locations": "120.334000,36.059000;120.384000,36.069000"}
            self.assertEqual(path, "geocode/regeo")
            district, code = districts[params["location"]]
            return {"status": "1", "regeocode": {"addressComponent": {
                "country": "中国", "province": "山东省", "city": "青岛市",
                "district": district, "adcode": code,
            }}}

        with (
            patch("travel_agent.skills.hotel_district.AMAP_API_KEY", "test-key"),
            patch("travel_agent.skills.hotel_district._get_amap", side_effect=get_amap),
        ):
            hotels = await verify_hotel_districts([first, second], "青岛，山东省")

        self.assertEqual(hotels, [
            {**first, "district": "市南区", "adcode": "370202", "district_source": "amap_reverse_geocode"},
            second,
        ])
