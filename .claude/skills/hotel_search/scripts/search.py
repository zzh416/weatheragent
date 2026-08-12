async def execute(arguments, context):
    """搜索酒店"""
    destination = arguments.get("destination", "")
    check_in = arguments.get("check_in", "")
    check_out = arguments.get("check_out", "")
    adults = arguments.get("adults", 1)

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="hotel",
        tool="search_hotels",
        mcp_args={
            "destination": destination,
            "check_in": check_in,
            "check_out": check_out,
            "adults": adults,
        },
        system_prompt=(
            "你是酒店预订专家。推荐酒店。返回JSON："
            '{"hotels": [{"name": "", "price": "", "rating": "", "location": "", "type": ""}]}'
        ),
        user_content=(
            f"推荐{destination}的酒店，入住{check_in}，退房{check_out}，"
            f"推荐5个性价比高的。"
        ),
        error_result={"error": "酒店搜索不可用", "hotels": []},
    )
#改进方案：
"""system_prompt=(
    "你是一位专业的酒店预订顾问，熟悉全球各大城市的住宿情况。\n"
    "请根据用户需求推荐性价比高的酒店。\n\n"
    "返回严格的JSON格式（不要有其他文字）：\n"
    "{\n"
    '  "hotels": [\n'
    "    {\n"
    '      "name": "酒店全名",\n'
    '      "price": "价格（含货币符号，如¥599）",\n'
    '      "rating": "评分（4.0-5.0之间的数字）",\n'
    '      "location": "详细位置描述",\n'
    '      "type": "酒店类型（经济型/舒适型/豪华型）",\n'
    '      "recommendation_reason": "推荐理由（一句话）"\n'
    "    }\n"
    "  ],\n"
    '  "total_count": 5,\n'
    '  "tips": "预订建议（如提前预订、选择含早等）"\n'
    "}\n\n"
    "确保推荐5家酒店，覆盖不同价位和区域。"
)"""