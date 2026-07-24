import json

async def execute(arguments, context):
    """优化行程顺序"""
    itinerary_json = arguments.get("itinerary_json", "")
    transport_data = arguments.get("transport_data", "")

    try:
        itinerary = json.loads(itinerary_json) if isinstance(itinerary_json, str) else itinerary_json
    except json.JSONDecodeError:
        return {"error": "无法解析行程数据"}

    llm_client = context.get("llm_client")
    if not llm_client:
        return {"optimized": itinerary}

    messages = [
        {"role": "system", "content": (
            "你是旅行路线优化专家。分析行程中每天的活动安排，检查地理位置是否合理，"
            "优化景点游览顺序减少交通时间。保持原有JSON结构，只优化活动顺序和交通方式。"
            "返回优化后的完整JSON。"
        )},
        {"role": "user", "content": (
            f"原始行程: {json.dumps(itinerary, ensure_ascii=False)}\n"
            f"交通数据: {transport_data}\n"
            f"请优化每天的景点游览顺序，减少不必要的往返。"
        )}
    ]

    try:
        resp = await async_llm_json(messages, temperature=0.3)
        result = json.loads(resp.choices[0].message.content)
        return {"optimized": result, "note": "已优化景点游览顺序"}
    except Exception as e:
        return {"optimized": itinerary, "note": f"优化失败，返回原行程: {e}"}
