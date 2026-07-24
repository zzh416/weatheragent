# travel_agent/mcp_servers/budget_server.py
"""Budget MCP Server — 汇率换算 + 预算模板"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import requests
from mcp.server.fastmcp import FastMCP

from travel_agent.config import EXCHANGE_API_URL, BUDGET_CURRENCY

mcp = FastMCP("budget")

# 地区消费水平参考（每人每天，CNY）
COST_REFERENCE = {
    "日本": {"餐饮": 300, "交通": 100, "门票": 150, "杂费": 100},
    "东京": {"餐饮": 350, "交通": 120, "门票": 150, "杂费": 100},
    "大阪": {"餐饮": 300, "交通": 100, "门票": 120, "杂费": 100},
    "京都": {"餐饮": 280, "交通": 80, "门票": 150, "杂费": 100},
    "泰国": {"餐饮": 100, "交通": 50, "门票": 100, "杂费": 50},
    "曼谷": {"餐饮": 120, "交通": 60, "门票": 100, "杂费": 50},
    "韩国": {"餐饮": 250, "交通": 80, "门票": 100, "杂费": 100},
    "首尔": {"餐饮": 250, "交通": 80, "门票": 100, "杂费": 100},
    "欧洲": {"餐饮": 400, "交通": 150, "门票": 200, "杂费": 150},
    "巴黎": {"餐饮": 400, "交通": 150, "门票": 200, "杂费": 150},
    "美国": {"餐饮": 500, "交通": 200, "门票": 250, "杂费": 200},
    "纽约": {"餐饮": 500, "交通": 200, "门票": 250, "杂费": 200},
    "东南亚": {"餐饮": 80, "交通": 40, "门票": 80, "杂费": 50},
}

# 默认模板
DEFAULT_COST = {"餐饮": 200, "交通": 80, "门票": 100, "杂费": 80}


@mcp.tool()
def get_exchange_rate(base: str = "CNY", targets: str = "JPY,USD,EUR,KRW,THB") -> dict:
    """获取实时汇率。返回基础货币对目标货币的汇率。

    Args:
        base: 基础货币代码，默认 CNY
        targets: 目标货币代码，逗号分隔，如 "JPY,USD"
    """
    try:
        resp = requests.get(f"{EXCHANGE_API_URL}/{base}", timeout=10)
        resp.raise_for_status()
        all_rates = resp.json().get("rates", {})

        target_list = [t.strip() for t in targets.split(",")]
        rates = {t: all_rates.get(t, "未知") for t in target_list}
        return {
            "base": base,
            "date": resp.json().get("date", ""),
            "rates": rates,
        }
    except Exception as e:
        return {"error": str(e), "rates": {}}


@mcp.tool()
def get_budget_template(destination: str, days: int, travelers: int = 1) -> dict:
    """获取目的地预算模板。返回各项费用的每日预算建议。

    Args:
        destination: 目的地，如"东京"、"日本"
        days: 旅行天数
        travelers: 出行人数
    """
    # 模糊匹配目的地
    cost = DEFAULT_COST
    for key, val in COST_REFERENCE.items():
        if key in destination or destination in key:
            cost = val
            break

    daily_per_person = sum(cost.values())
    total = daily_per_person * days * travelers

    return {
        "destination": destination,
        "days": days,
        "travelers": travelers,
        "daily_per_person": {**cost, "合计": daily_per_person},
        "total_estimate": total,
        "currency": BUDGET_CURRENCY,
        "breakdown": {
            "机票": {"suggested_percent": 40, "note": "往返含税"},
            "住宿": {"suggested_percent": 30, "note": f"{days}晚"},
            "餐饮": {"suggested_percent": 15, "note": f"{days}天 × {travelers}人"},
            "门票": {"suggested_percent": 8, "note": "景点 + 活动"},
            "交通": {"suggested_percent": 5, "note": "市内交通"},
            "其他": {"suggested_percent": 2, "note": "购物/纪念品/应急"},
        },
    }


@mcp.tool()
def calculate_budget(
    flight_cost: float = 0,
    hotel_cost: float = 0,
    days: int = 5,
    travelers: int = 1,
    destination: str = "",
    extra_costs: str = "",
) -> dict:
    """汇总旅行预算。输入已知费用，结合目的地消费水平计算总预算。

    Args:
        flight_cost: 机票总费用
        hotel_cost: 酒店总费用
        days: 旅行天数
        travelers: 出行人数
        destination: 目的地（用于匹配消费水平）
        extra_costs: 额外费用的 JSON 字符串，如 {"门票": 500, "餐饮": 1000}
    """
    import json

    # 获取目的地消费水平
    cost_template = DEFAULT_COST
    for key, val in COST_REFERENCE.items():
        if key in destination or destination in key:
            cost_template = val
            break

    # 计算每日费用
    daily_meal = cost_template["餐饮"] * travelers
    daily_transport = cost_template["交通"] * travelers
    daily_ticket = cost_template["门票"] * travelers
    daily_misc = cost_template["杂费"] * travelers

    meal_total = daily_meal * days
    transport_total = daily_transport * days
    ticket_total = daily_ticket * days
    misc_total = daily_misc * days

    # 解析额外费用
    extra = {}
    if extra_costs:
        try:
            extra = json.loads(extra_costs)
        except json.JSONDecodeError:
            pass

    grand_total = flight_cost + hotel_cost + meal_total + transport_total + ticket_total + misc_total
    for v in extra.values():
        if isinstance(v, (int, float)):
            grand_total += v

    return {
        "breakdown": {
            "机票": flight_cost,
            "住宿": hotel_cost,
            "餐饮": meal_total,
            "交通": transport_total,
            "门票": ticket_total,
            "杂费": misc_total,
        },
        "extra": extra,
        "total": grand_total,
        "currency": BUDGET_CURRENCY,
        "per_person": round(grand_total / travelers, 2) if travelers > 0 else grand_total,
    }


if __name__ == "__main__":
    mcp.run()
