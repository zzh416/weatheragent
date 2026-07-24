async def execute(arguments, context):
    """路线规划"""
    origin = arguments.get("origin", "")
    destination = arguments.get("destination", "")
    city = arguments.get("city", "")
    mode = arguments.get("mode", "transit")

    mode_names = {"transit": "公共交通", "driving": "驾车", "walking": "步行"}

    return await try_mcp_or_llm(
        mcp_manager=context.get("mcp_manager"),
        server="amap",
        tool="route_planning",
        mcp_args={"origin": origin, "destination": destination, "mode": mode},
        system_prompt=(
            "你熟悉城市交通。返回JSON："
            '{"routes": [{"mode": "", "duration": "", "cost": "", "steps": ""}]}'
        ),
        user_content=(
            f"从{city}的{origin}到{destination}，"
            f"{mode_names.get(mode, mode)}怎么走？耗时和费用？"
        ),
        error_result={"error": "路线规划失败"},
    )
