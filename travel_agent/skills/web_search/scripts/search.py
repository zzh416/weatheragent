async def execute(arguments, context):
    """联网搜索"""
    query = arguments.get("query", "")
    max_results = arguments.get("max_results", 5)

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="web_search",
        tool="search",
        mcp_args={"query": query, "max_results": max_results},
        system_prompt=(
            "你是信息检索专家。基于知识回答。返回JSON："
            '{"results": [{"title": "", "snippet": "", "relevance": ""}], "summary": ""}'
        ),
        user_content=f"搜索: {query}。提供最新的信息摘要。",
        error_result={"results": [], "summary": f"关于'{query}'，建议查阅官方渠道获取最新信息。"},
    )
