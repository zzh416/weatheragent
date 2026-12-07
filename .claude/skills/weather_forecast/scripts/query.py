async def execute(arguments, context):
    """通过 Open-Meteo 获取可核实的多日预报。"""
    city = arguments.get("city", "")
    if not city:
        return {"error": "缺少城市参数"}

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="weather",
        tool="get_weather_forecast",
        mcp_args={"city": city, "days": arguments.get("days", 10)},
        error_result={
            "city": city, "forecasts": [], "error": f"无法获取{city}天气预报",
        },
        provenance=context.get("lookup_provenance"),
        list_key="forecasts",
        mcp_timeout=20,
    )
