"""recover.py — 根据分类结果选择并执行恢复策略

输入: ErrorRecord dict + AnalysisResult dict + 分类结果 dict + 原始参数 dict
输出: {"root_cause": str, "recovery_strategy": str, "confidence": float, "fixed_arguments": dict}
"""

import json
import re


from typing import Optional

# 字段映射表
FIELD_MAP = {
    "hotel_name": "hotel",
    "city_name": "city",
    "destination_city": "destination",
    "start_date": "check_in",
    "end_date": "check_out",
    "location": "city",
    "place": "destination",
    "query_text": "query",
    "search_term": "keywords",
    "poi_type": "types",
    "travelers_count": "travelers",
    "budget_total": "budget",
    "preference": "preferences",
    "interests_list": "interests",
}

# 默认值表
DEFAULT_VALUES = {
    "city": None,       # 需要从 context 推断
    "days": 3,
    "check_in": None,   # 需要从 context 推断
    "check_out": None,
    "travelers": 1,
    "budget": 5000,
    "keywords": "",
    "temperature": 0.3,
    "max_results": 5,
    "radius": 1000,
    "mode": "transit",
    "adults": 1,
    "destination": None,
}


def execute(error_record: dict, analysis_result: dict, classify_result: dict,
            original_arguments: dict, context: Optional[dict] = None) -> dict:
    """选择恢复策略并生成修复后的参数

    Args:
        error_record: ErrorRecord dict
        analysis_result: AnalysisResult dict
        classify_result: classify.py 的输出
        original_arguments: 原始调用参数字典
        context: 执行上下文（含 destination, dates 等）

    Returns:
        {"root_cause": str, "recovery_strategy": str, "confidence": float, "fixed_arguments": dict}
    """
    strategy = classify_result.get("suggested_strategy")
    context = context or {}

    if not strategy:
        return {
            "root_cause": classify_result.get("reason", "未知错误"),
            "recovery_strategy": None,
            "confidence": 0.0,
            "fixed_arguments": original_arguments,
        }

    if strategy == "field_mapping":
        return _field_mapping(classify_result, original_arguments, context)

    elif strategy == "json_repair":
        return _json_repair(error_record, original_arguments)

    elif strategy == "default_value":
        return _default_value_fix(classify_result, original_arguments, context)

    elif strategy == "retry":
        return _retry_recover(classify_result, original_arguments)

    elif strategy == "mcp_fallback":
        return _mcp_fallback(error_record, original_arguments, context)

    elif strategy == "fallback_tool":
        return _fallback_tool(error_record, original_arguments)

    return {
        "root_cause": classify_result.get("reason", ""),
        "recovery_strategy": strategy,
        "confidence": 0.5,
        "fixed_arguments": original_arguments,
    }


def _field_mapping(classify_result: dict, args: dict, context: dict) -> dict:
    """字段映射策略：将缺失/错误键名通过精确匹配或模糊匹配映射为正确的参数名。"""
    missing_key = classify_result.get("missing_key", "")
    args = dict(args)  # 不修改原始 dict

    # 精确映射
    if missing_key in FIELD_MAP:
        new_key = FIELD_MAP[missing_key]
        value = args.pop(missing_key, None)
        if value is not None:
            args[new_key] = value
            return {
                "root_cause": f"字段 '{missing_key}' 映射为 '{new_key}'",
                "recovery_strategy": "field_mapping",
                "confidence": 0.9,
                "fixed_arguments": args,
            }

    # 模糊匹配：在 args 中找包含 missing_key 的键
    for key in list(args.keys()):
        if missing_key.lower() in key.lower() or key.lower() in missing_key.lower():
            value = args.pop(key)
            # 尝试找最匹配的标准键
            for std_key in DEFAULT_VALUES:
                if std_key in missing_key.lower() or missing_key.lower() in std_key:
                    args[std_key] = value
                    return {
                        "root_cause": f"模糊匹配: '{key}' → '{std_key}'",
                        "recovery_strategy": "field_mapping",
                        "confidence": 0.6,
                        "fixed_arguments": args,
                    }
            break

    # 无法映射 → default_value
    return _default_value_fix(classify_result, args, context)


def _json_repair(error_record: dict, args: dict) -> dict:
    """尝试修复 JSON 字符串参数"""
    args = dict(args)
    message = error_record.get("message", "")
    repaired = False

    for key, val in list(args.items()):
        if not isinstance(val, str):
            continue
        # 尝试提取和修复
        fixed = _try_repair_json(val)
        if fixed is not None:
            args[key] = json.dumps(fixed, ensure_ascii=False)
            repaired = True

    if repaired:
        return {
            "root_cause": "JSON 格式错误已修复",
            "recovery_strategy": "json_repair",
            "confidence": 0.7,
            "fixed_arguments": args,
        }
    return {
        "root_cause": f"JSON 修复失败: {message[:100]}",
        "recovery_strategy": "json_repair",
        "confidence": 0.2,
        "fixed_arguments": args,
    }


def _try_repair_json(text: str):
    """尝试从非标准文本中修复 JSON"""
    if not text or not isinstance(text, str):
        return None

    # 尝试1: 直接解析
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        pass

    # 尝试2: 提取 markdown 代码块
    match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except (json.JSONDecodeError, ValueError):
            pass

    # 尝试3: 找到 { } 区间
    start = text.find('{')
    end = text.rfind('}') + 1
    if start >= 0 and end > start:
        candidate = text[start:end]
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            pass

    # 尝试4: 修复常见问题后重试
    try:
        fixed = text.replace("'", '"')
        fixed = re.sub(r'(\w+):', r'"\1":', fixed)
        fixed = re.sub(r',\s*}', '}', fixed)
        fixed = re.sub(r',\s*]', ']', fixed)
        return json.loads(fixed)
    except (json.JSONDecodeError, ValueError):
        pass

    return None


def _default_value_fix(classify_result: dict, args: dict, context: dict) -> dict:
    """为缺失参数补充默认值"""
    args = dict(args)
    error_type = classify_result.get("error_type", "")
    msg = error_record_msg = classify_result.get("reason", "")

    # 检查 args 中缺少哪些常见参数
    for key, default in DEFAULT_VALUES.items():
        if key not in args or args[key] is None:
            # 尝试从 context 获取
            if key in context:
                args[key] = context[key]
            elif key == "city" and "destination" in context:
                args[key] = context["destination"]
            elif key == "destination" and "destination" in context:
                args[key] = context["destination"]
            elif default is not None:
                args[key] = default

    return {
        "root_cause": "缺失参数已补充默认值",
        "recovery_strategy": "default_value",
        "confidence": 0.6,
        "fixed_arguments": args,
    }


def _retry_recover(classify_result: dict, args: dict) -> dict:
    """重试策略 — 不修改参数，直接标记重试"""
    return {
        "root_cause": classify_result.get("reason", "临时错误，可重试"),
        "recovery_strategy": "retry",
        "confidence": 0.5,
        "fixed_arguments": args,
    }


def _mcp_fallback(error_record: dict, args: dict, context: dict) -> dict:
    """MCP 降级：标记使用 LLM 替代"""
    args = dict(args)
    args["_mcp_fallback"] = True  # 标记降级，Skill 脚本识别后跳过 MCP 直接 LLM
    mcp_server = error_record.get("mcp_server", "")
    return {
        "root_cause": f"MCP Server '{mcp_server}' 不可用，降级到 LLM/本地计算",
        "recovery_strategy": "mcp_fallback",
        "confidence": 0.8,
        "fixed_arguments": args,
    }


def _fallback_tool(error_record: dict, args: dict) -> dict:
    """Tool 降级：使用替代 Tool"""
    args = dict(args)
    args["_use_fallback_tool"] = True
    return {
        "root_cause": "Tool 调用失败，使用替代方案",
        "recovery_strategy": "fallback_tool",
        "confidence": 0.7,
        "fixed_arguments": args,
    }
