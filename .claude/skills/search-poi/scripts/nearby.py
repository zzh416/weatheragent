async def execute(arguments, context):
    """周边搜索"""
    location = arguments.get("location", "")
    keywords = arguments.get("keywords", "")
    radius = arguments.get("radius", 1000)

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="amap",
        tool="nearby_search",
        mcp_args={"location": location, "keywords": keywords, "radius": radius},
        system_prompt=(
            "你熟悉城市地理。返回周边设施。返回JSON："
            '{"locations": [{"name": "", "distance": "", "type": ""}]}'
        ),
        user_content=f"{location}周边有哪些{keywords}？请列出5个。",
        error_result={"error": "周边搜索失败"},
    )
