# memory/profile_builder.py
# LLM 驱动的画像生成器

import json
from collections import Counter


def build_user_profile(user_id: str, profile_store, call_llm_fn,
                       query_sample_limit: int = 50) -> dict:
    """
    基于历史查询生成用户画像。

    1. 从 profile_store 读取最近 N 条查询历史
    2. 统计常规指标：城市频次、指标频次
    3. 调用 LLM 分析历史查询，生成自然语言画像
    4. 写入 profile_store

    返回: {"profile_text": str, "city_freq": dict, "metric_freq": dict}
    """
    queries = profile_store.get_recent_queries(user_id, limit=query_sample_limit)

    if not queries:
        return {"profile_text": "", "city_freq": {}, "metric_freq": {}}

    # 统计城市频次和指标频次
    city_counter = Counter()
    metric_counter = Counter()

    for q in queries:
        city = q.get("city", "")
        if city:
            city_counter[city] += 1

        metrics_str = q.get("metrics", "[]")
        try:
            metrics = json.loads(metrics_str) if isinstance(metrics_str, str) else metrics_str
        except json.JSONDecodeError:
            metrics = []
        for m in metrics:
            metric_counter[m] += 1

    # 构建历史查询文本
    query_lines = []
    for i, q in enumerate(queries, 1):
        query_text = q.get("query", "")
        query_lines.append(f"{i}. \"{query_text}\"")

    history_text = "\n".join(query_lines)

    # 调用 LLM 生成画像
    prompt = f"""根据以下用户历史查询记录，分析用户行为模式并生成用户画像：

【历史查询】
{history_text}

【统计数据】
- 最常查询城市：{dict(city_counter.most_common(5))}
- 最关注指标：{dict(metric_counter.most_common(5))}
- 总查询次数：{len(queries)}

请输出 JSON（不要包含其他内容）：
{{
  "persona": "该用户主要关注...（一段自然语言描述）",
  "interests": ["兴趣1", "兴趣2"],
  "response_strategy": "给 AI 助手的个性化回应策略建议"
}}"""

    messages = [
        {"role": "system", "content": "你是一个用户行为分析专家，擅长从查询历史中分析用户行为模式和偏好。"},
        {"role": "user", "content": prompt}
    ]

    try:
        response = call_llm_fn(messages, temperature=0.3)
        content = response.choices[0].message.content

        # 解析 LLM 输出
        profile_data = _parse_llm_response(content)
    except Exception as e:
        # LLM 调用失败 → 降级：只更新统计数据，保留旧画像文本
        import logging
        logging.getLogger("WeatherAgent").warning(
            f"画像生成 LLM 调用失败（降级保留旧画像）: {e}"
        )
        profile_data = {
            "persona": "",
            "interests": [],
            "response_strategy": ""
        }

    # 保存画像文本到 profile_store
    profile_text = profile_data.get("persona", "")
    profile_store.save_profile_text(user_id, profile_text)

    return {
        "profile_text": profile_text,
        "city_freq": dict(city_counter.most_common(10)),
        "metric_freq": dict(metric_counter.most_common(10)),
        "interests": profile_data.get("interests", []),
        "response_strategy": profile_data.get("response_strategy", ""),
    }


def _parse_llm_response(content: str) -> dict:
    """解析 LLM 返回的 JSON，带容错。"""
    """解析 LLM 返回的 JSON，带容错"""
    # 尝试直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    # 尝试提取 ```json ... ``` 块
    if "```json" in content:
        start = content.index("```json") + 7
        end = content.index("```", start)
        try:
            return json.loads(content[start:end].strip())
        except (json.JSONDecodeError, ValueError):
            pass

    # 返回默认
    return {"persona": "", "interests": [], "response_strategy": ""}
