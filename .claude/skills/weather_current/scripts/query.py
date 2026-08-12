async def execute(arguments, context):
    """当前天气 — 高德 maps_weather MCP 获取实时天气，不可用时用季节气候常识（标注不确定性）。"""
    city = arguments.get("city", "")
    if not city:
        return {"error": "缺少城市参数"}

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="amap",
        tool="maps_weather",
        mcp_args={"city": city},
        system_prompt=(
            "你是气候顾问，不是气象站。你没有实时数据，只能根据{city}的季节规律提供典型天气描述。"
            "明确标注'非实时数据'。返回JSON："
            '{"city":"","temperature":"季节典型值","feels_like":"","humidity":"","weather":"","summary":"","note":"非实时数据，基于气候均值"}'
        ),
        user_content=f"描述{city}当前季节的典型天气特征（温度、湿度、穿衣建议），标注为气候均值而非实时数据。",
        error_result={
            "city": city, "temperature": "未知", "weather": "暂无实时数据",
            "summary": f"{city}天气数据暂不可用，请根据目的地和季节常识判断",
            "note": "天气服务不可用"
        },
    )
