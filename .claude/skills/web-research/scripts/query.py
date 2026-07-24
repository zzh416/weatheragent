import json

async def execute(arguments, context):
    """知识查询 — 使用异步 LLM 调用避免阻塞事件循环"""
    topic = arguments.get("topic", "")
    extra_context = arguments.get("extra_context", "")

    llm_client = context.get("llm_client")
    if not llm_client:
        return {"topic": topic, "summary": f"关于'{topic}'，需要LLM服务来回答。"}

    messages = [
        {"role": "system", "content": (
            "你是资深旅行顾问，对各国的消费水平、文化习俗、旅行注意事项有深入了解。"
            "请用中文简洁回答，提供实用建议。返回JSON："
            '{"topic": "", "summary": "", "details": [], "tips": []}'
        )},
        {"role": "user", "content": f"主题：{topic}\n上下文：{extra_context}\n请提供详细且实用的信息。"}
    ]

    try:
        resp = await async_llm_json(messages, temperature=0.3)
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        return {"topic": topic, "summary": f"查询失败: {e}"}
