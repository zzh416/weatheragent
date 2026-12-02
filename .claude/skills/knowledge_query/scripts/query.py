import json
import re

def _try_parse_json(text):
    """三级 JSON 提取。"""
    try: return json.loads(text)
    except (json.JSONDecodeError, TypeError): pass
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if m:
        try: return json.loads(m.group(1))
        except (json.JSONDecodeError, TypeError): pass
    m = re.search(r'(\{.*\}|\[.*\])', text, re.DOTALL)
    if m:
        try: return json.loads(m.group(1))
        except (json.JSONDecodeError, TypeError): pass
    return None

async def execute(arguments, context):
    """知识查询 — LLM 常识回答，三级 JSON 提取兜底。"""
    topic = arguments.get("topic", "")
    extra_context = arguments.get("extra_context", "")

    if not topic:
        return {"topic": "", "summary": "未指定查询主题", "error": "未指定查询主题"}
    if not context.get("llm_client"):
        return {"topic": topic, "summary": "LLM 服务不可用", "error": "LLM 服务不可用"}

    try:
        resp = await async_llm_json(
            [{"role": "system", "content": "你是资深旅行顾问。用中文回答。返回JSON：{\"topic\":\"\",\"summary\":\"\",\"details\":[],\"tips\":[]}"},
             {"role": "user", "content": f"主题：{topic}\n上下文：{extra_context}\n请提供详细且实用的信息。"}],
            temperature=0.3
        )
        content = resp.choices[0].message.content
        parsed = _try_parse_json(content)
        if isinstance(parsed, dict) and parsed:
            return parsed
        return {"topic": topic, "summary": str(content)[:500], "details": [], "tips": []}
    except Exception:
        return {"topic": topic, "summary": "攻略建议暂不可用", "error": "攻略建议暂不可用", "details": [], "tips": []}
