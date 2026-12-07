from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from travel_agent.skills.hotel_proximity import rank_hotels_for_itinerary


class HotelProximityTests(IsolatedAsyncioTestCase):
    async def test_prefers_hotel_near_actual_daily_stops_over_provider_order(self):
        days = [
            {"date": "2026-12-08", "schedule": [{"location": "市博物馆"}, {"location": "未确认酒店"}]},
            {"date": "2026-12-09", "schedule": [{"location": "历史展馆"}, {"location": "城市公园"}]},
        ]
        hotels = [
            {"name": "远处酒店", "gps_coordinates": {"longitude": 118.60, "latitude": 32.01}},
            {"name": "附近酒店", "gps_coordinates": {"longitude": 118.78, "latitude": 32.01}, "price": "¥400"},
            {"name": "无坐标酒店"},
        ]
        pois = [
            {"name": "市博物馆", "location": "118.791,32.02"},
            {"name": "历史展馆", "location": "118.795,32.03"},
            {"name": "其它未安排景点", "location": "118.61,32.02"},
        ]

        async def amap(path, params):
            if path == "assistant/coordinate/convert":
                self.assertEqual(params["coordsys"], "gps")
                return {"locations": "118.61,32.02;118.79,32.02"}
            self.assertEqual(params, {"keywords": "城市公园", "city": "南京市", "citylimit": "true"})
            return {"pois": [
                {"name": "城市公园", "cityname": "其他市", "location": "118.61,32.02"},
                {"name": "城市公园", "cityname": "南京市", "location": "118.792,32.021"},
            ]}

        with (
            patch("travel_agent.skills.hotel_proximity.AMAP_API_KEY", "test-key"),
            patch("travel_agent.skills.hotel_proximity._query_amap", side_effect=amap),
        ):
            ranked = await rank_hotels_for_itinerary("南京市，江苏省", days, hotels, pois)

        self.assertEqual([hotel["name"] for hotel in ranked], ["附近酒店", "远处酒店", "无坐标酒店"])
        self.assertEqual(ranked[0]["price"], "¥400")
        match = ranked[0]["itinerary_proximity"]
        self.assertLess(match["average_km"], 2)
        self.assertEqual(match["nearest_place"], "市博物馆")
        self.assertEqual(match["days"][1]["places"], ["历史展馆", "城市公园"])
        self.assertNotIn("itinerary_proximity", ranked[-1])

    async def test_unavailable_coordinates_keep_the_original_candidates(self):
        hotels = [{"name": "城市候选", "gps_coordinates": {"longitude": 118.78, "latitude": 32.01}}]
        days = [{"date": "2026-12-08", "schedule": [{"location": "市博物馆"}]}]
        with (
            patch("travel_agent.skills.hotel_proximity.AMAP_API_KEY", "test-key"),
            patch("travel_agent.skills.hotel_proximity._query_amap", return_value={}),
        ):
            result = await rank_hotels_for_itinerary("南京市", days, hotels, [])

        self.assertEqual(result, hotels)
