async def execute(arguments, context):
    """查询多日天气预报"""
    city = arguments.get("city", "")
    days = arguments.get("days", 5)
    if not city:
        return {"error": "缺少城市参数"}

    mcp_manager = context.get("mcp_manager")
    if mcp_manager:
        result = await mcp_manager.call_tool("weather", "get_weather_forecast", {"city": city, "days": days})
        return result

    return {"error": "天气服务不可用，请检查 MCP Server 状态"}
