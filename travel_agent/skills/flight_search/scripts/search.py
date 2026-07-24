async def execute(arguments, context):
    """搜索航班"""
    departure = arguments.get("departure", "")
    arrival = arguments.get("arrival", "")
    outbound_date = arguments.get("outbound_date", "")
    return_date = arguments.get("return_date", "")

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="flight",
        tool="search_flights",
        mcp_args={
            "departure": departure,
            "arrival": arrival,
            "outbound_date": outbound_date,
            "return_date": return_date,
        },
        system_prompt=(
            "你熟悉国际航班。返回JSON："
            '{"flights": [{"airline": "", "price": "", "duration": "", '
            '"type": "直飞/中转", "departure_time": "", "arrival_time": ""}]}'
        ),
        user_content=f"从{departure}到{arrival}，{outbound_date}出发，推荐3个航班选择。",
        error_result={"error": "航班搜索不可用", "flights": []},
    )
