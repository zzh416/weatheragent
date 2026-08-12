import json

async def execute(arguments, context):
    """生成每日行程 — 支持批量（多日）和单日（Python 已分配区域）两种模式。"""
    destination = arguments.get("destination", "")
    origin = arguments.get("origin", "")
    dates = arguments.get("dates", "")
    weather_data = arguments.get("weather_data", "{}")
    attractions = arguments.get("attractions", "[]")
    interests = arguments.get("interests", "")
    single_day = arguments.get("single_day", False)
    zone_hint = arguments.get("zone_hint", "")
    previous_days = arguments.get("previous_days", "")
    day_of_week = arguments.get("day_of_week", "")

    llm_client = context.get("llm_client")
    if not llm_client:
        return {"error": "行程生成需要LLM服务"}

    if single_day:
        # Python 已分配区域，LLM 只填活动描述
        system_prompt = (
            "你是旅行规划师。根据给定的区域和景点，为这一天安排4个时段的活动。"
            "必须使用输入中指定的确切日期，不要自己编造日期。"
            "返回JSON：{'days': [{'date': '必须等于输入中的日期', 'day_of_week': '', 'weather_summary': '',"
            "'schedule': [{'time': '上午/中午/下午/晚上', 'activity': '', 'location': '', 'transport': '', 'tips': ''}]}]}"
        )
        user_prompt = (
            f"{destination}{day_of_week or ''} | 区域：{zone_hint}\n"
            f"天气：{weather_data}\n景点：{attractions[:800]}\n兴趣：{interests}\n"
            f"已安排：{previous_days or '无'}\n"
            f"{origin and f'出发地：{origin} | ' or ''}"
            f"只安排这一天，每个时段1-2个活动，不要涵盖已安排过的。"
        )
    else:
        # 批量模式（兼容旧调用）
        system_prompt = (
            "你是资深旅行规划师。根据天气、景点、酒店数据生成逐日行程。"
            "返回JSON：{'destination': '', 'dates': '', 'days': ["
            "{'date': '', 'day_of_week': '', 'weather_summary': '',"
            "'schedule': [{'time': '上午/中午/下午/晚上', 'activity': '', 'location': '', 'transport': '', 'tips': ''}]}]}"
        )
        user_prompt = (
            f"{origin and f'出发地：{origin} | ' or ''}目的地：{destination}\n"
            f"日期：{dates}\n天气：{weather_data}\n景点：{attractions[:1500]}\n兴趣：{interests}\n\n"
            f"全程在{destination}及周边游玩，不要跨省跨市。"
        )

    try:
        resp = await async_llm_json([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ], temperature=0.5)
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        return {"error": f"行程生成失败: {e}"}
