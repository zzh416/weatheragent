async def execute(arguments, context):
    """多日天气预报 — 高德 maps_weather MCP 获取实时预报，不可用时用季节气候常识（标注不确定性）。"""
    city = arguments.get("city", "")
    days = arguments.get("days", 5)
    if not city:
        return {"error": "缺少城市参数"}

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="amap",
        tool="maps_weather",
        mcp_args={"city": city},
        system_prompt=(
            "你是气候顾问，不是天气预报员。你没有实时数据，只能根据{city}的历史气候规律给出{month}月的典型天气范围。"
            "明确标注'以下为气候均值，非实时预报'。返回JSON："
            '{"city":"","forecast":[{"date":"","temp_high":0,"temp_low":0,"weather":"","note":"气候均值，非实时预报"}],'
            '"disclaimer":"以下为历史气候均值，非实时天气预报数据"}'
        ),
        user_content=f"提供{city}未来{days}天期间的典型气候特征（温度范围、降水概率、穿衣建议），标注为气候均值。",
        error_result={
            "city": city, "forecast": [],
            "error": f"无法获取{city}天气预报",
            "disclaimer": "天气数据暂不可用，请根据目的地和季节常识性判断"
        },
    )
