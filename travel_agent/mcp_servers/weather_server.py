# travel_agent/mcp_servers/weather_server.py
"""Weather MCP Server — 封装 OpenWeatherMap API"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from collections import Counter
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from mcp.server.fastmcp import FastMCP

from travel_agent.config import OPENWEATHER_API_KEY

mcp = FastMCP("weather")

# 复用现有 API 调用层
session = requests.Session()
retries = Retry(total=0, status_forcelist=[500, 502, 503, 504])
adapter = HTTPAdapter(max_retries=retries)
session.mount("http://", adapter)
session.mount("https://", adapter)

CITY_MAP = {
    "北京": "Beijing,CN", "上海": "Shanghai,CN", "广州": "Guangzhou,CN",
    "深圳": "Shenzhen,CN", "东京": "Tokyo,JP", "伦敦": "London,UK",
    "巴黎": "Paris,FR", "纽约": "New York,US", "首尔": "Seoul,KR",
    "曼谷": "Bangkok,TH", "新加坡": "Singapore,SG",
}

def normalize_city(city: str) -> str:
    """将中文城市名转换为 OpenWeatherMap 格式的城市名。"""
    return CITY_MAP.get(city, city)


@mcp.tool()
def get_current_weather(city: str) -> dict:
    """查询城市当前天气。返回温度、湿度、天气描述和体感温度。

    Args:
        city: 城市名称（中文或英文），如"东京"、"Tokyo"、"北京"
    """
    city = normalize_city(city)
    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {"q": city, "appid": OPENWEATHER_API_KEY, "units": "metric", "lang": "zh_cn"}

    try:
        resp = session.get(url, params=params, timeout=5)
        if resp.status_code == 404:
            return {"error": f"未找到城市: {city}"}
        if resp.status_code != 200:
            return {"error": resp.text}
        data = resp.json()
        return {
            "city": data.get("name"),
            "temperature": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "weather": data["weather"][0]["main"].lower(),
            "description": data["weather"][0]["description"],
            "summary": f"{data.get('name')} 当前{data['weather'][0]['description']}，气温{data['main']['temp']}°C，体感{data['main']['feels_like']}°C，湿度{data['main']['humidity']}%"
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_weather_forecast(city: str, days: int = 5) -> dict:
    """查询城市多日天气预报。返回每日平均温度、湿度、主要天气状况和出行建议。

    Args:
        city: 城市名称（中文或英文）
        days: 预报天数，默认5天
    """
    city = normalize_city(city)
    url = "https://api.openweathermap.org/data/2.5/forecast"
    params = {"q": city, "appid": OPENWEATHER_API_KEY, "units": "metric", "lang": "zh_cn"}

    try:
        resp = session.get(url, params=params, timeout=5)
        if resp.status_code != 200:
            return {"error": resp.text if resp.status_code != 404 else f"未找到城市: {city}"}

        data = resp.json()
        # 按天聚合 3 小时数据
        daily = {}
        for item in data["list"]:
            date = item["dt_txt"].split(" ")[0]
            if date not in daily:
                daily[date] = {"temps": [], "feels_like": [], "humidity": [], "weather": [],
                               "descriptions": []}
            daily[date]["temps"].append(item["main"]["temp"])
            daily[date]["feels_like"].append(item["main"]["feels_like"])
            daily[date]["humidity"].append(item["main"]["humidity"])
            daily[date]["weather"].append(item["weather"][0]["main"].lower())
            daily[date]["descriptions"].append(item["weather"][0]["description"])

        forecast = []
        for date, vals in sorted(daily.items())[:days]:
            main_weather = Counter(vals["weather"]).most_common(1)[0][0]
            avg_temp = sum(vals["temps"]) / len(vals["temps"])
            avg_humidity = sum(vals["humidity"]) / len(vals["humidity"])
            forecast.append({
                "date": date,
                "avg_temp": round(avg_temp, 1),
                "avg_humidity": round(avg_humidity, 0),
                "weather": main_weather,
                "description": Counter(vals["descriptions"]).most_common(1)[0][0],
            })

        return {
            "city": data["city"]["name"],
            "forecast": forecast,
            "summary": _generate_summary(city, forecast)
        }
    except Exception as e:
        return {"error": str(e)}


def _generate_summary(city: str, forecast: list) -> str:
    """根据天气预报数据生成可读的天气摘要文本。"""
    if not forecast:
        return f"{city} 暂无预报数据"
    parts = [f"{d['date']}: {d['weather']} {d['avg_temp']}°C" for d in forecast]
    return f"{city} 未来天气:\n" + "\n".join(parts)


if __name__ == "__main__":
    mcp.run()
