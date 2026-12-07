from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from travel_agent.mcp_servers.weather_server import get_weather_forecast


def response(payload):
    return Mock(status_code=200, **{"json.return_value": payload})


def location(name, province, latitude, longitude, feature_code="PPLA"):
    return {
        "name": name, "admin1": province, "country_code": "CN", "feature_code": feature_code,
        "latitude": latitude, "longitude": longitude,
    }


class WeatherServerTests(TestCase):
    def setUp(self):
        amap_key = patch("travel_agent.mcp_servers.weather_server.AMAP_API_KEY", "")
        amap_key.start()
        self.addCleanup(amap_key.stop)

    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_gets_ten_local_dates_and_decodes_weather(self, get):
        dates = [(date(2026, 12, 2) + timedelta(days=offset)).isoformat() for offset in range(10)]
        get.side_effect = [
            response({"results": [location("南京", "江苏", 32.06, 118.79)]}),
            response({"utc_offset_seconds": 28800, "daily": {
                "time": dates, "weather_code": [61] * 10,
                "temperature_2m_max": [12.4] * 10, "temperature_2m_min": [3] * 10,
            }}),
        ]

        result = get_weather_forecast("南京市，江苏省")

        self.assertEqual(result["city"], "南京")
        self.assertEqual(result["utc_offset_seconds"], 28800)
        self.assertEqual([row["date"] for row in result["forecasts"]], dates)
        self.assertEqual(result["forecasts"][-1], {
            "date": dates[-1], "weather": "小雨", "temp_high": 12.4, "temp_low": 3,
        })
        self.assertEqual(get.call_args_list[0].args, ("https://geocoding-api.open-meteo.com/v1/search",))
        self.assertEqual(get.call_args_list[0].kwargs["params"]["countryCode"], "CN")
        self.assertEqual(get.call_args.args, ("https://api.open-meteo.com/v1/forecast",))
        self.assertEqual(get.call_args.kwargs["params"], {
            "latitude": 32.06, "longitude": 118.79, "timezone": "auto",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min", "forecast_days": 10,
        })

    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_uses_city_in_requested_province_and_respects_requested_horizon(self, get):
        get.side_effect = [
            response({"results": [
                location("青岛", "辽宁", 40, 123), location("青岛", "山东", 36, 120, "ISL"),
            ]}),
            response({"results": [location("青岛市", "山东", 36.06, 120.38, "PPLA2")]}),
            response({"daily": {
                "time": ["2026-12-02"], "weather_code": [3],
                "temperature_2m_max": [8], "temperature_2m_min": [-1],
            }}),
        ]

        result = get_weather_forecast("青岛市，山东省", days=7)

        self.assertTrue(result["forecasts"])
        self.assertEqual(get.call_args_list[1].kwargs["params"]["name"], "青岛市")
        self.assertEqual(get.call_args.kwargs["params"]["latitude"], 36.06)
        self.assertEqual(get.call_args.kwargs["params"]["forecast_days"], 7)

    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_rejects_a_city_in_another_province(self, get):
        get.return_value = response({"results": [location("青岛", "辽宁", 40, 123)]})

        result = get_weather_forecast("青岛，山东省")

        self.assertEqual(result["forecasts"], [])
        self.assertIn("error", result)
        self.assertEqual(get.call_count, 2)

    @patch("travel_agent.mcp_servers.weather_server.AMAP_API_KEY", "amap-test-key")
    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_uses_amap_for_an_unresolved_chinese_place(self, get):
        get.side_effect = [
            response({}),
            response({}),
            response({"status": "1", "geocodes": [
                {"province": "吉林省", "level": "市", "location": "129.47,42.91"},
            ]}),
            response({"daily": {"time": ["2026-12-02"], "weather_code": [0]}}),
        ]

        result = get_weather_forecast("延边州，吉林省")

        self.assertEqual(result["forecasts"], [{"date": "2026-12-02", "weather": "晴"}])
        self.assertIn("key", get.call_args_list[2].kwargs["params"])
        self.assertNotIn("key", get.call_args.kwargs["params"])

    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_skips_dates_without_weather_without_shifting_remaining_values(self, get):
        get.side_effect = [
            response({"results": [location("北京", "北京", 39.9, 116.4)]}),
            response({"daily": {
                "time": ["2026-12-02", "2026-12-03", "2026-12-04"],
                "weather_code": [0, None, 2],
                "temperature_2m_max": [9, None, 10], "temperature_2m_min": [2, None, 3],
            }}),
        ]

        self.assertEqual(get_weather_forecast("北京")["forecasts"], [
            {"date": "2026-12-02", "weather": "晴", "temp_high": 9, "temp_low": 2},
            {"date": "2026-12-04", "weather": "多云", "temp_high": 10, "temp_low": 3},
        ])

    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_empty_provider_data_is_an_error(self, get):
        get.side_effect = [
            response({"results": [location("北京", "北京", 39.9, 116.4)]}),
            response({"daily": {"time": []}}),
        ]

        result = get_weather_forecast("北京")

        self.assertEqual(result["forecasts"], [])
        self.assertIn("error", result)

    @patch("travel_agent.mcp_servers.weather_server.requests.get")
    def test_request_error_omits_the_url(self, get):
        get.side_effect = requests.ConnectionError("Failed URL: https://provider.invalid/test")

        result = get_weather_forecast("北京")

        self.assertEqual(result["forecasts"], [])
        self.assertIn("error", result)
        self.assertNotIn("provider.invalid", str(result))
