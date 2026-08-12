import json
import re

def _parse_price(val) -> float:
    """解析价格：数字直接返回，字符串去符号后转数字。"""
    if isinstance(val, (int, float)):
        return float(val)
    if not val or not isinstance(val, str):
        return 0
    # 去掉常见货币符号、逗号、空格
    cleaned = re.sub(r'[$￥¥,，\s]', '', val)
    # 提取数字部分（支持小数）
    nums = re.findall(r'[\d.]+', cleaned)
    return float(nums[0]) if nums else 0


def _extract_hotels(data) -> list:
    """从各种格式中提取酒店列表。"""
    if data is None:
        return []
    if isinstance(data, str):
        try: data = json.loads(data)
        except (json.JSONDecodeError, TypeError): return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        # 尝试常见字段名
        for key in ("hotels", "properties", "data", "results"):
            if key in data:
                return data[key]
        return [data]  # 单个酒店对象
    return []


async def execute(arguments, context):
    """按价格、评分、位置筛选酒店。MCP 失败时本地计算。"""
    hotels_data = arguments.get("hotels_data", "")
    max_price = arguments.get("max_price", 0)
    min_rating = arguments.get("min_rating", 0)
    location_keyword = arguments.get("location_keyword", "")

    # 先提取酒店列表（内联 helper 避免 exec 命名空间问题）
    def _extract(data):
        if data is None: return []
        if isinstance(data, str):
            try: data = json.loads(data)
            except (json.JSONDecodeError, TypeError): return []
        if isinstance(data, list): return data
        if isinstance(data, dict):
            for key in ("hotels", "properties", "data", "results"):
                if key in data: return data[key]
            return [data]
        return []
    hotels = _extract(hotels_data)
    if not hotels:
        return {"filtered": [], "count": 0, "error": "无有效酒店数据"}

    # 优先 MCP
    mcp_manager = context.get("mcp_manager")
    if mcp_manager and (max_price or min_rating or location_keyword):
        try:
            result = await mcp_manager.call_tool("hotel", "filter_hotels", {
                "hotels_json": json.dumps(hotels, ensure_ascii=False),
                "max_price": max_price,
                "min_rating": min_rating,
                "location_keyword": location_keyword,
            })
            # MCP 成功且无 error 才返回
            if isinstance(result, dict) and "error" not in result:
                return result
        except Exception:
            logger("warning", "MCP 酒店筛选失败，降级到本地筛选")

    # 无筛选条件直接返回全部
    if not max_price and not min_rating and not location_keyword:
        return {"filtered": hotels, "count": len(hotels)}

    # 本地降级筛选
    filtered = []
    for h in hotels:
        if max_price > 0:
            p = _parse_price(h.get("price") or h.get("rate_per_night", {}).get("extracted_lowest", 0))
            if p > max_price:
                continue
        if min_rating > 0:
            try:
                r = float(h.get("rating") or h.get("overall_rating", 0))
                if r < min_rating:
                    continue
            except (ValueError, TypeError):
                pass
        if location_keyword and location_keyword not in str(h.get("location", "")):
            continue
        filtered.append(h)

    return {"filtered": filtered, "count": len(filtered)}
