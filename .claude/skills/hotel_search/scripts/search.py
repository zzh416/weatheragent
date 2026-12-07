async def execute(arguments, context):
    """搜索酒店"""
    destination = arguments.get("destination", "")
    check_in = arguments.get("check_in", "")
    check_out = arguments.get("check_out", "")
    adults = arguments.get("adults", 1)
    area = (arguments.get("area_preference") or "").strip()
    mcp_args = {
        "destination": destination,
        "check_in": check_in,
        "check_out": check_out,
        "adults": adults,
    }
    if area:
        mcp_args["area_preference"] = area
    area_hint = f"希望住在{area}附近。" if area else ""

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="hotel",
        tool="search_hotels",
        mcp_args=mcp_args,
        system_prompt=(
            "你是旅行顾问。提供需要核实的住宿候选，省略实时价格、评分和库存。返回JSON："
            '{"hotels": [{"name": "", "location": "", "type": ""}]}'
        ),
        user_content=(
            f"推荐{destination}的酒店，入住{check_in}，退房{check_out}，"
            f"推荐5个性价比高的。{area_hint}"
        ),
        error_result={"error": "酒店搜索不可用", "hotels": []},
        provenance=context.get("lookup_provenance"),
        list_key="hotels",
        mcp_timeout=18,
    )
