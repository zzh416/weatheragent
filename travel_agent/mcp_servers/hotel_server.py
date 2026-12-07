# travel_agent/mcp_servers/hotel_server.py
"""Hotel MCP Server — 封装 SerpAPI Google Hotels 搜索"""

import logging
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import requests
from mcp.server.fastmcp import FastMCP

from travel_agent.config import SERPAPI_API_KEY

mcp = FastMCP("hotel")

SERPAPI_URL = "https://serpapi.com/search"
logger = logging.getLogger("travel_agent.mcp_servers.hotel")


def _provider_failure(code: str, status: int | None = None, *, detail: str = "", has_area: bool = False) -> dict:
    logger.warning("SerpAPI 酒店查询失败 code=%s status=%s has_area=%s detail=%s", code, status, has_area, detail,
                   extra={"event": "hotel_provider_failed"})
    return {
        "error": "酒店来源请求失败",
        "hotels": [],
        "count": 0,
        "provider_error_code": code,
        "provider_http_status": status,
    }


def _safe_error_detail(message: str, *request_values: str) -> str:
    for value in sorted(filter(None, request_values), key=len, reverse=True):
        message = re.sub(re.escape(value), "[已隐去]", message, flags=re.IGNORECASE)
    message = re.sub(r"(?i)https?://[^\s]+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[已隐去]", message)
    return " ".join(message.split())[:240]


def _serpapi_error_code(status: int, message: str) -> str:
    detail = message.casefold()
    if status in (401, 403):
        return "serpapi_auth"
    if status == 429:
        return "serpapi_quota_or_rate_limit"
    if status >= 500:
        return "serpapi_server_error"
    if "check_in_date" in detail or "check-in date" in detail:
        return "serpapi_check_in_date"
    if "check_out_date" in detail or "check-out date" in detail:
        return "serpapi_check_out_date"
    if status == 200 and any(indicator in detail for indicator in (
        "hasn't returned any results", "did not return any results", "no results found", "no hotels found",
    )):
        return "serpapi_no_results"
    if status == 400:
        return "serpapi_bad_request"
    return "serpapi_search_error"


@mcp.tool()
def search_hotels(
    destination: str,
    check_in: str = "",
    check_out: str = "",
    adults: int = 1,
    currency: str = "CNY",
    gl: str = "cn",
    hl: str = "zh-cn",
    area_preference: str = "",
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
        area_preference: 可选的酒店搜索区域或地标，如"市南区"、"五四广场"
    """
    area_preference = area_preference.strip()
    has_area = bool(area_preference)
    params = {
        "engine": "google_hotels",
        "q": f"{destination} {area_preference}" if area_preference else destination,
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
    except requests.exceptions.Timeout:
        return _provider_failure("serpapi_timeout", has_area=has_area)
    except requests.RequestException:
        return _provider_failure("serpapi_network_error", has_area=has_area)

    try:
        data = resp.json()
    except ValueError:
        code = _serpapi_error_code(resp.status_code, "") if not resp.ok else "serpapi_invalid_json"
        return _provider_failure(code, resp.status_code, has_area=has_area)
    detail = data.get("error") if isinstance(data, dict) else None
    if not resp.ok or detail:
        message = detail if isinstance(detail, str) else ""
        code = _serpapi_error_code(resp.status_code, message)
        safe_detail = _safe_error_detail(message, SERPAPI_API_KEY, params["q"], destination, area_preference)
        if code == "serpapi_no_results":
            logger.info("SerpAPI 酒店查询无候选 status=%s has_area=%s detail=%s", resp.status_code, has_area,
                        safe_detail, extra={"event": "hotel_provider_empty"})
            return {
                "destination": destination, "check_in": check_in, "check_out": check_out,
                "hotels": [], "count": 0, "provider_error_code": code, "cacheable": False,
            }
        return _provider_failure(
            code, resp.status_code, detail=safe_detail, has_area=has_area,
        )
    if not isinstance(data, dict) or not isinstance(data.get("properties", []), list):
        return _provider_failure("serpapi_invalid_response", resp.status_code, has_area=has_area)

    try:
        hotels = []
        for h in data.get("properties", [])[:10]:
            nightly = h.get("rate_per_night") or {}
            total = h.get("total_rate") or {}
            nearby_places = h.get("nearby_places") or []
            nearby_landmark = nearby_places[0].get("name", "") if nearby_places else ""
            hotel = {
                "name": h.get("name", "未知"),
                "price": nightly.get("lowest") or nightly.get("display_price") or "未知",
                "nightly_price_amount": nightly.get("extracted_lowest", nightly.get("extracted_display_price")),
                "currency": currency,
                "rating": h.get("overall_rating", "暂无"),
                "location": nearby_landmark,
                "nearby_landmark": nearby_landmark,
                "type": h.get("type", "酒店"),
                "thumbnail": h.get("images", [{}])[0].get("thumbnail", "") if h.get("images") else "",
                "link": h.get("link", ""),
            }
            if total:
                hotel["total_price"] = total.get("lowest") or total.get("display_price")
            if h.get("gps_coordinates"):
                hotel["gps_coordinates"] = h["gps_coordinates"]
            address = h.get("address")
            if isinstance(address, str) and address.strip():
                hotel["address"] = address.strip()
            hotels.append(hotel)

        return {
            "destination": destination,
            "check_in": check_in,
            "check_out": check_out,
            "hotels": hotels,
            "count": len(hotels),
        }
    except (AttributeError, IndexError, TypeError, ValueError):
        return _provider_failure("serpapi_invalid_property", resp.status_code, has_area=has_area)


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
    from travel_agent.utils.file_logging import configure_file_logging

    configure_file_logging()
    mcp.run()
