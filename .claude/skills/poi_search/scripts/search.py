async def execute(arguments, context):
    """搜索 POI"""
    keywords = arguments.get("keywords", "")
    city = arguments.get("city", "")
    types = arguments.get("types", "")

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="amap",
        tool="maps_text_search",
        mcp_args={"keywords": keywords, "city": city, "types": types},
        system_prompt=(
            "你是旅行专家。根据需求推荐景点/美食。返回JSON："
            '{"pois": [{"name": "", "type": "", "address": "", "rating": "", "reason": ""}]}'
        ),
        user_content=f"在{city}搜索{keywords}相关的{'景点' if not types else types}，推荐5个最好的，简要说明理由。",
        error_result={"error": "POI 搜索不可用", "pois": []},
    )
#批量搜索 搜索历史和个性化推荐