import json

async def execute(arguments, context):
    """筛选酒店"""
    hotels_data = arguments.get("hotels_data", "")
    max_price = arguments.get("max_price", 0)
    min_rating = arguments.get("min_rating", 0)
    location_keyword = arguments.get("location_keyword", "")

    mcp_manager = context.get("mcp_manager")
    if mcp_manager:
        try:
            result = await mcp_manager.call_tool("hotel", "filter_hotels", {
                "hotels_json": hotels_data,
                "max_price": max_price,
                "min_rating": min_rating,
                "location_keyword": location_keyword,
            })
            return result
        except Exception:
            logger("warning", "MCP 酒店筛选失败，降级到本地筛选")
            pass
    # 本地降级筛选
    try:
        data = json.loads(hotels_data) if isinstance(hotels_data, str) else hotels_data
        if isinstance(data, dict):
            hotels = data.get("hotels", [])
        else:
            hotels = data

        filtered = []
        for h in hotels:
            if max_price > 0:
                try:
                    price_str = str(h.get("price", "")).replace("¥", "").replace(",", "").replace("元", "")
                    if float(price_str) > max_price:
                        continue
                except ValueError:
                    pass
            if min_rating > 0:
                try:
                    if float(h.get("rating", 0)) < min_rating:
                        continue
                except (ValueError, TypeError):
                    pass
            if location_keyword:
                if location_keyword not in str(h.get("location", "")):
                    continue
            filtered.append(h)

        return {"filtered": filtered, "count": len(filtered)}
    except (json.JSONDecodeError, TypeError) as e:
        return {"error": f"数据解析失败: {e}", "filtered": [], "count": 0}
