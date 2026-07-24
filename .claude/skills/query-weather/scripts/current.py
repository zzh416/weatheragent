async def execute(arguments, context):
    """查询当前天气"""
    city = arguments.get("city", "")
    if not city:
        return {"error": "缺少城市参数"}

    mcp_manager = context.get("mcp_manager")
    if mcp_manager:
        result = await mcp_manager.call_tool("weather", "get_current_weather", {"city": city})
        return result

    # 降级：返回提示
    return {"error": "天气服务不可用，请检查 MCP Server 状态"}
