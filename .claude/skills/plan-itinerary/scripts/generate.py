import json

async def execute(arguments, context):
    """生成每日行程"""
    destination = arguments.get("destination", "")
    dates = arguments.get("dates", "")
    weather_data = arguments.get("weather_data", "{}")
    attractions = arguments.get("attractions", "[]")
    hotel = arguments.get("hotel", "{}")
    interests = arguments.get("interests", "")
    budget_info = arguments.get("budget_info", "{}")

    llm_client = context.get("llm_client")
    if not llm_client:
        return {"error": "行程生成需要LLM服务"}

    system_prompt = (
        "你是资深旅行规划师。根据用户需求和提供的天气、景点、酒店数据，生成详细的逐日行程。\n"
        "要求：\n"
        "1. 每天分为上午、中午、下午、晚上四个时段\n"
        "2. 每个时段安排具体活动和餐饮\n"
        "3. 雨天安排室内活动，晴天安排户外\n"
        "4. 考虑景点之间的交通便利性\n"
        "5. 每天2-3个主要景点\n"
        "返回JSON：{'destination': '', 'dates': '', 'days': [\n"
        "  {'date': '', 'day_of_week': '', 'weather_summary': '',\n"
        "   'schedule': [\n"
        "     {'time': '上午', 'activity': '', 'location': '', 'transport': '', 'tips': ''},\n"
        "     {'time': '中午', 'activity': '', 'location': '', 'food': '', 'tips': ''},\n"
        "     {'time': '下午', 'activity': '', 'location': '', 'transport': '', 'tips': ''},\n"
        "     {'time': '晚上', 'activity': '', 'location': '', 'food': '', 'tips': ''}\n"
        "   ]}\n"
        "], 'overall_tips': []}"
    )

    try:
        resp = await async_llm_json([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": (
                f"目的地：{destination}\n日期：{dates}\n兴趣：{interests}\n"
                f"天气：{weather_data}\n景点：{attractions}\n"
                f"酒店：{hotel}\n预算：{budget_info}"
            )}
        ], temperature=0.5)
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        return {"error": f"行程生成失败: {e}"}
