import json


async def execute(arguments: dict, context: dict) -> dict:
    """评估行程质量"""
    itinerary_str = arguments.get("itinerary", "{}")
    weather_str = arguments.get("weather_data", "{}")
    budget_str = arguments.get("budget_data", "{}")
    attraction_str = arguments.get("attraction_data", "{}")
    destination = arguments.get("destination", "")

    try:
        itinerary = json.loads(itinerary_str) if isinstance(itinerary_str, str) else itinerary_str
    except (json.JSONDecodeError, TypeError):
        itinerary = {}

    try:
        weather_data = json.loads(weather_str) if isinstance(weather_str, str) else weather_str
    except (json.JSONDecodeError, TypeError):
        weather_data = {}

    try:
        budget_data = json.loads(budget_str) if isinstance(budget_str, str) else budget_str
    except (json.JSONDecodeError, TypeError):
        budget_data = {}

    try:
        attraction_data = json.loads(attraction_str) if isinstance(attraction_str, str) else attraction_str
    except (json.JSONDecodeError, TypeError):
        attraction_data = {}

    llm_client = context.get("llm_client")
    if not llm_client:
        return _basic_evaluate(itinerary, weather_data, budget_data, destination)

    system_prompt = (
        "你是一个严格的旅行行程评估专家。对行程进行5项检查并评分。\n\n"
        "检查项（每项0-20分）:\n"
        "1. time_conflict: 时间安排是否合理\n"
        "2. route_reasonability: 路线是否合理\n"
        "3. weather_risk: 天气影响评估\n"
        "4. budget_overrun: 预算是否超支\n"
        "5. opening_hours: 营业时间匹配\n\n"
        '返回 JSON: {"checks": {}, "suggestions": [], "score": int}'
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": (
            f"目的地: {destination}\n"
            f"行程: {json.dumps(itinerary, ensure_ascii=False)}\n"
            f"天气: {json.dumps(weather_data, ensure_ascii=False)}\n"
            f"预算: {json.dumps(budget_data, ensure_ascii=False)}\n"
            f"请评估并给出0-100的总评分。"
        )},
    ]

    try:
        resp = await async_llm_json(messages, temperature=0.3)
        result = json.loads(resp.choices[0].message.content)
        return result
    except Exception:
        return _basic_evaluate(itinerary, weather_data, budget_data, destination)


def _basic_evaluate(itinerary: dict, weather_data: dict, budget_data: dict, destination: str) -> dict:
    checks = {
        "time_conflict": 15,
        "route_reasonability": 15,
        "weather_risk": 15,
        "budget_overrun": 15,
        "opening_hours": 15,
    }
    suggestions = []

    days = itinerary.get("days", [])
    if not days:
        checks["time_conflict"] = 10
        suggestions.append("缺少每日行程安排")

    if isinstance(weather_data, dict):
        summary = weather_data.get("summary", "")
        if "雨" in str(summary):
            checks["weather_risk"] = 10
            suggestions.append("有雨天，建议准备室内备选方案")

    if isinstance(budget_data, dict):
        budget_summary = budget_data.get("budget_summary", {})
        total = budget_summary.get("total", 0)
        if total == 0:
            checks["budget_overrun"] = 10
            suggestions.append("预算数据不完整")

    score = sum(checks.values())
    return {"checks": checks, "suggestions": suggestions, "score": min(score, 100)}
