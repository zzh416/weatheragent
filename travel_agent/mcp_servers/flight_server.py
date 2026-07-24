# travel_agent/mcp_servers/flight_server.py
"""Flight MCP Server — 封装 SerpAPI Google Flights 搜索"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Windows MCP stdio 必须用 UTF-8，否则中文输出变成 GBK 导致 client 解码失败
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import requests
from mcp.server.fastmcp import FastMCP

from travel_agent.config import SERPAPI_API_KEY

mcp = FastMCP("flight")

SERPAPI_URL = "https://serpapi.com/search"

from travel_agent.mcp_servers.airport_mapper import resolve_destination


@mcp.tool()
def search_flights(
    departure: str,
    arrival: str,
    outbound_date: str = "",
    return_date: str = "",
    adults: int = 1,
    currency: str = "CNY",
    gl: str = "us",
    hl: str = "en",
) -> dict:
    """搜索航班信息。返回航班列表，包含航司、价格、时间、中转等信息。

    Args:
        departure: 出发城市代码，如"PEK"、"北京"
        arrival: 到达城市代码，如"TYO"、"东京"
        outbound_date: 出发日期，格式 YYYY-MM-DD
        return_date: 返程日期（可选）
        adults: 成人数量
        currency: 货币代码
        gl: 搜索国家
        hl: 界面语言
    """
    dep_code = resolve_destination(departure)
    arr_code = resolve_destination(arrival)

    params = {
        "engine": "google_flights",
        "departure_id": dep_code,
        "arrival_id": arr_code,
        "api_key": SERPAPI_API_KEY,
        "currency": currency,
        "gl": gl,
        "hl": hl,
    }

    # type=1 Round Trip (需要 return_date), type=2 One Way (不需要)
    if return_date:
        params["type"] = "1"
        params["return_date"] = return_date
    else:
        params["type"] = "2"

    if outbound_date:
        params["outbound_date"] = outbound_date
    if adults:
        params["adults"] = adults

    try:
        resp = requests.get(SERPAPI_URL, params=params, timeout=15)
        if not resp.ok:
            return {
                "error": f"{resp.status_code} {resp.reason}",
                "status_code": resp.status_code,
                "request_url": resp.url,
                "flights": [], "count": 0,
            }
        data = resp.json()

        flights = []
        # 最佳航班
        for f in data.get("best_flights", [])[:5]:
            flights.append(_parse_flight(f))

        # 如果没有最佳航班，取其他航班
        if not flights:
            for f in data.get("other_flights", [])[:5]:
                flights.append(_parse_flight(f))

        price_insights = data.get("price_insights", {})

        return {
            "departure": departure,
            "arrival": arrival,
            "outbound_date": outbound_date,
            "return_date": return_date,
            "flights": flights,
            "count": len(flights),
            "price_range": {
                "lowest": price_insights.get("lowest_price", "未知"),
                "typical": price_insights.get("typical_price_range", "未知"),
            },
        }
    except Exception as e:
        return {"error": str(e), "flights": [], "count": 0}


def _parse_flight(flight: dict) -> dict:
    """解析单条航班信息，提取价格、航段、中转等字段。"""
    layovers = flight.get("layovers", [])
    legs = flight.get("flights", [])
    leg_info = []
    total_duration = 0
    for leg in legs:
        dep = leg.get("departure_airport", {})
        arr = leg.get("arrival_airport", {})
        leg_info.append({
            "airline": leg.get("airline", "未知航司"),
            "flight_number": leg.get("flight_number", ""),
            "departure": f"{dep.get('name', '')} {dep.get('time', '')}",
            "arrival": f"{arr.get('name', '')} {arr.get('time', '')}",
            "duration": leg.get("duration", 0),
        })
        total_duration += leg.get("duration", 0)

    return {
        "price": flight.get("price", "未知"),
        "total_duration": total_duration,
        "layovers": len(layovers),
        "layover_cities": [l.get("name", "") for l in layovers],
        "legs": leg_info,
        "type": "直飞" if not layovers else f"中转{len(layovers)}次",
    }


if __name__ == "__main__":
    mcp.run()
