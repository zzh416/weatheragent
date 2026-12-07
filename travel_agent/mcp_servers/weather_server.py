"""通过 Open-Meteo 提供目的地当地的逐日天气。"""

from datetime import date
from itertools import zip_longest
from math import isfinite
from pathlib import Path
import sys

import requests
from mcp.server.fastmcp import FastMCP

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from travel_agent.config import AMAP_API_KEY, WEATHER_FORECAST_DAYS

mcp = FastMCP("weather")

_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
_AMAP_GEOCODING_URL = "https://restapi.amap.com/v3/geocode/geo"
_MAX_FORECAST_DAYS = 16
_DAILY_FIELDS = ("weather_code", "temperature_2m_max", "temperature_2m_min")
_WEATHER_CODES = {
    0: "晴", 1: "大部晴朗", 2: "多云", 3: "阴", 45: "雾", 48: "雾凇",
    51: "小毛毛雨", 53: "毛毛雨", 55: "强毛毛雨", 56: "弱冻毛毛雨", 57: "强冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨", 66: "弱冻雨", 67: "强冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "小阵雨", 81: "中阵雨", 82: "强阵雨", 85: "小阵雪", 86: "大阵雪",
    95: "雷暴", 96: "雷暴伴小冰雹", 97: "强雷暴", 99: "雷暴伴大冰雹",
}
_CITY_ALIASES = {
    "北京": "Beijing,CN", "上海": "Shanghai,CN", "广州": "Guangzhou,CN",
    "深圳": "Shenzhen,CN", "天津": "Tianjin,CN", "重庆": "Chongqing,CN",
    "香港": "Hong Kong,HK", "澳门": "Macau,MO", "澳門": "Macau,MO",
    "东京": "Tokyo,JP", "伦敦": "London,GB", "巴黎": "Paris,FR",
    "纽约": "New York,US", "首尔": "Seoul,KR", "曼谷": "Bangkok,TH",
    "新加坡": "Singapore,SG", "台北": "Taipei,TW", "臺北": "Taipei,TW",
}
_REGION_CODES = {"香港": "HK", "澳门": "MO", "澳門": "MO", "台湾": "TW", "台灣": "TW", "臺灣": "TW"}
_MAINLAND_REGIONS = {
    "北京": ("beijing",), "上海": ("shanghai",), "天津": ("tianjin",), "重庆": ("chongqing",),
    "河北": ("hebei",), "山西": ("shanxi",),
    "内蒙古": ("内蒙古自治区", "inner mongolia", "nei mongol", "neimenggu"),
    "辽宁": ("liaoning",), "吉林": ("jilin",), "黑龙江": ("heilongjiang",),
    "江苏": ("jiangsu",), "浙江": ("zhejiang",), "安徽": ("anhui",),
    "福建": ("fujian",), "江西": ("jiangxi",), "山东": ("shandong",),
    "河南": ("henan",), "湖北": ("hubei",), "湖南": ("hunan",), "广东": ("guangdong",),
    "广西": ("广西壮族自治区", "guangxi", "guangxi zhuang"), "海南": ("hainan",),
    "四川": ("sichuan",), "贵州": ("guizhou",), "云南": ("yunnan",),
    "西藏": ("西藏自治区", "tibet", "xizang"),
    "陕西": ("shaanxi",), "甘肃": ("gansu",), "青海": ("qinghai",),
    "宁夏": ("宁夏回族自治区", "ningxia", "ningxia hui"),
    "新疆": ("新疆维吾尔自治区", "xinjiang", "xinjiang uyghur", "xinjiang uygur"),
}


def _place_name(value: str) -> str:
    return value.strip().removesuffix("特别行政区").removesuffix("特別行政區").removesuffix("市").removesuffix("省")


def _region_name(value: object) -> str:
    if not isinstance(value, str):
        return ""
    name = _place_name(value).casefold()
    for suffix in (" province", " municipality", " autonomous region", " sheng", " shi"):
        name = name.removesuffix(suffix)
    return next((region for region, aliases in _MAINLAND_REGIONS.items() if name in aliases), name)


def _get(url: str, params: dict) -> dict:
    response = requests.get(url, params=params, timeout=(2, 3), allow_redirects=False)
    if response.status_code != 200:
        raise requests.RequestException()
    payload = response.json()
    return payload if isinstance(payload, dict) else {}


def _has_coordinates(location: dict) -> bool:
    lat, lon = location.get("latitude"), location.get("longitude")
    return type(lat) in (int, float) and type(lon) in (int, float) and -90 <= lat <= 90 and -180 <= lon <= 180


def _open_meteo_location(query: str, country: str, region: str, exact_name: str) -> dict | None:
    params = {"name": query, "language": "zh", "count": 30}
    if country:
        params["countryCode"] = country
    rows = _get(_GEOCODING_URL, params).get("results")
    matches = [
        row for row in rows if isinstance(row, dict)
        and str(row.get("feature_code", "")).startswith("PPL")
        and (not country or row.get("country_code") == country)
        and (not region or _region_name(row.get("admin1")) == region)
        and (not exact_name or _region_name(row.get("name")) == exact_name)
        and _has_coordinates(row)
    ] if isinstance(rows, list) else []
    # 优先选行政中心，避免同名村镇。
    return next((row for row in matches if row["feature_code"].startswith(("PPLA", "PPLC"))),
                matches[0] if matches else None)


def _amap_location(name: str, qualifier: str) -> dict | None:
    if not AMAP_API_KEY or AMAP_API_KEY.startswith("your-"):
        return None
    payload = _get(_AMAP_GEOCODING_URL, {
        "address": f"{qualifier}{name}", "key": AMAP_API_KEY,
    })
    rows = payload.get("geocodes")
    if payload.get("status") != "1" or not isinstance(rows, list):
        return None
    for row in rows:
        if not isinstance(row, dict) or _region_name(row.get("province")) != _region_name(qualifier):
            continue
        if row.get("level") not in ("市", "区县", "开发区") or not isinstance(row.get("location"), str):
            continue
        try:
            longitude, latitude = map(float, row["location"].split(","))
        except ValueError:
            continue
        location = {"name": name, "latitude": latitude, "longitude": longitude}
        if _has_coordinates(location):
            return location
    return None


def _locate(city: str) -> dict | None:
    label, _, qualifier = (part.strip() for part in city.replace("，", ",").partition(","))
    name = _place_name(label)
    region = _region_name(qualifier)
    country = _REGION_CODES.get(region, "CN" if region in _MAINLAND_REGIONS else "")
    if country:
        admin1 = region if country == "CN" else ""
        location = _open_meteo_location(name, country, admin1, name.casefold())
        if location:
            return location
        if country == "CN":
            return _open_meteo_location(f"{name}市", country, admin1, name.casefold()) or _amap_location(label, qualifier)
        # 港澳台地名的本地写法有时需要英文或完整市名才能匹配。
    alias, _, alias_country = _CITY_ALIASES.get(name, "").partition(",")
    if alias and (not qualifier or country == alias_country):
        return _open_meteo_location(alias, alias_country, "", "")
    query = city.replace("，", ",") if qualifier and not country else name
    return _open_meteo_location(query, country, "", "")


def _daily_forecasts(daily: dict) -> list[dict]:
    dates = daily.get("time")
    if not isinstance(dates, list):
        return []
    series = [daily.get(key) for key in _DAILY_FIELDS]
    forecasts = []
    for day, code, high, low in zip_longest(dates, *(values if isinstance(values, list) else [] for values in series)):
        try:
            row = {"date": date.fromisoformat(day).isoformat()}
        except (TypeError, ValueError):
            continue
        if type(code) is int and code in _WEATHER_CODES:
            row["weather"] = _WEATHER_CODES[code]
        if type(high) in (float, int) and isfinite(high):
            row["temp_high"] = high
        if type(low) in (float, int) and isfinite(low):
            row["temp_low"] = low
        if len(row) > 1:
            forecasts.append(row)
    return forecasts


@mcp.tool()
def get_weather_forecast(city: str, days: int = WEATHER_FORECAST_DAYS) -> dict:
    """查询当地逐日天气和摄氏温度，默认十天，最多十六天。"""
    city = city.strip()
    empty = {"city": city, "forecasts": []}
    if not city:
        return {**empty, "error": "缺少城市参数"}
    if days < 1:
        return empty
    days = min(days, _MAX_FORECAST_DAYS)
    try:
        location = _locate(city)
        if not location:
            return {**empty, "error": "未找到目的地坐标"}
        payload = _get(_FORECAST_URL, {
            "latitude": location["latitude"], "longitude": location["longitude"], "timezone": "auto",
            "daily": ",".join(_DAILY_FIELDS), "forecast_days": days,
        })
    except (requests.RequestException, ValueError):
        return {**empty, "error": "天气服务请求失败"}

    daily = payload.get("daily")
    forecasts = _daily_forecasts(daily) if isinstance(daily, dict) else []
    if not forecasts:
        return {**empty, "error": "Open-Meteo 暂无预报数据"}
    return {
        "city": location["name"], "forecasts": forecasts[:days],
        "utc_offset_seconds": payload.get("utc_offset_seconds"),
    }


if __name__ == "__main__":
    mcp.run()
