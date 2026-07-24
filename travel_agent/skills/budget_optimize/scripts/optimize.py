import json

async def execute(arguments, context):
    """预算优化"""
    budget_data = arguments.get("budget_data", "{}")
    total_budget = arguments.get("total_budget", 0)
    preferences = arguments.get("preferences", "")

    try:
        data = json.loads(budget_data) if isinstance(budget_data, str) else budget_data
    except json.JSONDecodeError:
        data = {"raw": budget_data}

    llm_client = context.get("llm_client")
    if not llm_client:
        return {"analysis": "建议在预算范围内合理安排各项支出。"}

    messages = [
        {"role": "system", "content": (
            "你是旅行预算优化专家。分析用户预算数据，给出优化建议。"
            "包括：哪些可以省、哪些值得多花、如何重新分配。"
            "返回JSON：{'analysis': '', 'optimized': {}, 'savings': '', 'tips': []}"
        )},
        {"role": "user", "content": (
            f"当前预算数据: {json.dumps(data, ensure_ascii=False)}\n"
            f"总预算: {total_budget} CNY\n"
            f"用户偏好: {preferences}\n"
            f"请分析并给出优化建议。"
        )}
    ]

    try:
        resp = await async_llm_json(messages, temperature=0.5)
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        return {"error": str(e)}
