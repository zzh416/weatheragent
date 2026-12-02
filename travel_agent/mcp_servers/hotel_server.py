# travel_agent/mcp_servers/hotel_server.py
"""Hotel MCP Server — 封装 SerpAPI Google Hotels 搜索"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import requests
from mcp.server.fastmcp import FastMCP

from travel_agent.config import SERPAPI_API_KEY

mcp = FastMCP("hotel")

SERPAPI_URL = "https://serpapi.com/search"


@mcp.tool()
def search_hotels(
    destination: str,
    check_in: str = "",
    check_out: str = "",
    adults: int = 1,
    currency: str = "CNY",
    gl: str = "cn",
    hl: str = "zh-cn",
) -> dict:
    """搜索目的地酒店。返回酒店列表，包含名称、价格、评分、位置等信息。

    Args:
        destination: 目的地，如"东京"、"Tokyo"
        check_in: 入住日期，格式 YYYY-MM-DD
        check_out: 退房日期，格式 YYYY-MM-DD
        adults: 成人数量
        currency: 货币代码，默认 CNY
        gl: 搜索国家代码
        hl: 界面语言
    """
    params = {
        "engine": "google_hotels",
        "q": destination,
        "api_key": SERPAPI_API_KEY,
        "currency": currency,
        "gl": gl,
        "hl": hl,
    }
    if check_in:
        params["check_in_date"] = check_in
    if check_out:
        params["check_out_date"] = check_out
    if adults:
        params["adults"] = adults

    try:
        resp = requests.get(SERPAPI_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if data.get("error"):
            return {"error": "酒店来源返回错误", "hotels": [], "count": 0}

        hotels = []
        for h in data.get("properties", [])[:10]:
            nightly = h.get("rate_per_night") or {}
            total = h.get("total_rate") or {}
            hotel = {
                "name": h.get("name", "未知"),
                "price": nightly.get("lowest") or nightly.get("display_price") or "未知",
                "nightly_price_amount": nightly.get("extracted_lowest", nightly.get("extracted_display_price")),
                "currency": currency,
                "rating": h.get("overall_rating", "暂无"),
                "location": h.get("nearby_places", [{}])[0].get("name", "") if h.get("nearby_places") else "",
                "type": h.get("type", "酒店"),
                "thumbnail": h.get("images", [{}])[0].get("thumbnail", "") if h.get("images") else "",
                "link": h.get("link", ""),
            }
            if total:
                hotel["total_price"] = total.get("lowest") or total.get("display_price")
            if h.get("gps_coordinates"):
                hotel["gps_coordinates"] = h["gps_coordinates"]
            hotels.append(hotel)

        return {
            "destination": destination,
            "check_in": check_in,
            "check_out": check_out,
            "hotels": hotels,
            "count": len(hotels),
        }
    except (requests.RequestException, ValueError):
        return {"error": "酒店来源请求失败", "hotels": [], "count": 0}


@mcp.tool()
def filter_hotels(
    hotels_json: str,
    max_price: float = 0,
    min_rating: float = 0,
    location_keyword: str = "",
) -> dict:
    """在搜索结果中按条件筛选酒店。

    Args:
        hotels_json: 酒店搜索结果的 JSON 字符串
        max_price: 最高价格限制
        min_rating: 最低评分限制
        location_keyword: 位置关键词筛选，如"新宿"、"秋叶原"
    """
    import json
    try:
        hotels = json.loads(hotels_json) if isinstance(hotels_json, str) else hotels_json
        if isinstance(hotels, dict):
            hotels = hotels.get("hotels", [])
    except (json.JSONDecodeError, TypeError):
        return {"error": "无法解析酒店数据", "filtered": [], "count": 0}

    filtered = []
    for h in hotels:
        # 价格筛选
        if max_price > 0:
            price_str = str(h.get("nightly_price_amount") or h.get("price", ""))
            try:
                price_num = float(price_str.replace("¥", "").replace("￥", "").replace(",", "").replace("元", ""))
                if price_num > max_price:
                    continue
            except ValueError:
                pass

        # 评分筛选
        if min_rating > 0:
            try:
                rating = float(h.get("rating", 0))
                if rating < min_rating:
                    continue
            except (ValueError, TypeError):
                pass

        # 位置筛选
        if location_keyword:
            loc = h.get("location", "")
            if location_keyword not in loc:
                continue

        filtered.append(h)

    return {"filtered": filtered, "count": len(filtered)}


if __name__ == "__main__":
    mcp.run()
