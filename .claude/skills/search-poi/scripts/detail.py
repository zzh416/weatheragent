async def execute(arguments, context):
    """获取景点详情"""
    poi_name = arguments.get("poi_name", "")
    city = arguments.get("city", "")

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="amap",
        tool="poi_detail",
        mcp_args={"name": poi_name, "city": city},
        system_prompt=(
            "你是旅行专家。提供景点基本信息。返回JSON："
            '{"name": "", "open_time": "", "ticket": "", "tips": "", "rating": ""}'
        ),
        user_content=f"请提供{city}的{poi_name}的详细信息：营业时间、门票价格、游玩建议。",
        error_result={"error": "景点详情查询失败"},
    )
