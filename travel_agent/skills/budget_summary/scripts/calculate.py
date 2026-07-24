async def execute(arguments, context):
    """预算汇总"""
    flight_cost = arguments.get("flight_cost", 0) or 3000
    hotel_cost = arguments.get("hotel_cost", 0) or 2000
    days = arguments.get("days", 5)
    travelers = arguments.get("travelers", 1)
    destination = arguments.get("destination", "")

    mcp_manager = context.get("mcp_manager")
    if mcp_manager:
        try:
            result = await mcp_manager.call_tool("budget", "calculate_budget", {
                "flight_cost": flight_cost,
                "hotel_cost": hotel_cost,
                "days": days,
                "travelers": travelers,
                "destination": destination,
            })
            return result
        except Exception:
            logger("warning", "MCP 预算汇总失败，降级到本地计算")
            pass
    # 本地降级
    daily_cost = 500 * travelers
    total = flight_cost + hotel_cost + daily_cost * days

    return {
        "breakdown": {
            "机票": flight_cost,
            "住宿": hotel_cost,
            "餐饮交通等": daily_cost * days,
        },
        "total": total,
        "per_person": round(total / travelers, 2) if travelers > 0 else total,
        "currency": "CNY",
    }
