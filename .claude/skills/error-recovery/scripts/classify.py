"""classify.py — 错误分类，判断是否可恢复及严重程度

输入: ErrorRecord (JSON dict)
输出: {"error_type": str, "severity": str, "recoverable": bool, "suggested_strategy": str}
"""

def execute(error_record: dict) -> dict:
    """对单个错误进行分类

    Args:
        error_record: ErrorRecord 的 model_dump() 结果

    Returns:
        分类结果 dict
    """
    error_type = error_record.get("error_type", "unknown_error")
    exc_name = error_record.get("exception_type", "")
    message = error_record.get("message", "")

    # 不可恢复的错误类型
    if error_type in ("cancelled_error",):
        return {
            "error_type": error_type,
            "severity": "high",
            "recoverable": False,
            "suggested_strategy": None,
            "reason": "CancelledError 由事件循环取消触发，无法在当前请求中恢复",
        }

    # KeyError → field_mapping
    if exc_name == "KeyError":
        missing_key = _extract_missing_key(message)
        return {
            "error_type": error_type,
            "severity": "medium",
            "recoverable": True,
            "suggested_strategy": "field_mapping",
            "missing_key": missing_key,
            "reason": f"KeyError: 缺少字段 '{missing_key}'，可尝试字段映射或默认值",
        }

    # JSON 错误 → json_repair
    if "jsondecode" in exc_name.lower() or "jsondecode" in message.lower():
        return {
            "error_type": "validation_error",
            "severity": "medium",
            "recoverable": True,
            "suggested_strategy": "json_repair",
            "reason": "JSON 解析失败，可尝试提取和修复 JSON 字符串",
        }

    # TypeError / ValueError / AttributeError → default_value
    if exc_name in ("TypeError", "ValueError", "AttributeError"):
        return {
            "error_type": error_type,
            "severity": "medium",
            "recoverable": True,
            "suggested_strategy": "default_value",
            "reason": f"数据校验错误 ({exc_name})，可尝试补充默认值",
        }

    # 超时 → retry
    if error_type in ("timeout_error",) or "timeout" in exc_name.lower():
        return {
            "error_type": error_type,
            "severity": "high",
            "recoverable": True,
            "suggested_strategy": "retry",
            "reason": "操作超时，可重试（最多3次）",
        }

    # MCP 错误 → mcp_fallback
    if error_type in ("mcp_error",):
        if "缺少 api key" in message.lower() or "不可用（缺少" in message:
            strategy = "mcp_fallback"
        elif "connection" in message.lower():
            strategy = "retry"  # 先重试，失败再降级
        else:
            strategy = "mcp_fallback"
        return {
            "error_type": error_type,
            "severity": "high",
            "recoverable": True,
            "suggested_strategy": strategy,
            "reason": f"MCP 错误，建议策略: {strategy}",
        }

    # LLM 错误 → retry + fallback
    if error_type in ("llm_error",):
        return {
            "error_type": error_type,
            "severity": "critical",
            "recoverable": True,
            "suggested_strategy": "retry",
            "reason": "LLM 调用失败，可重试",
        }

    # Tool 错误 → retry / fallback_tool
    if error_type in ("tool_error",):
        return {
            "error_type": error_type,
            "severity": "medium",
            "recoverable": True,
            "suggested_strategy": "fallback_tool",
            "reason": "Tool 调用失败，可使用替代 Tool",
        }

    # Skill 错误 → 根据消息判断
    if error_type in ("skill_error",):
        msg_lower = message.lower()
        if "mcp" in msg_lower:
            return {
                "error_type": error_type,
                "severity": "high",
                "recoverable": True,
                "suggested_strategy": "mcp_fallback",
                "reason": "Skill 因 MCP 失败，建议 MCP 降级",
            }
        elif "取消" in msg_lower or "cancelled" in msg_lower:
            return {
                "error_type": error_type,
                "severity": "high",
                "recoverable": False,
                "suggested_strategy": None,
                "reason": "Skill 被取消，无法恢复",
            }
        else:
            return {
                "error_type": error_type,
                "severity": "medium",
                "recoverable": True,
                "suggested_strategy": "retry",
                "reason": "通用 Skill 错误，可尝试重试",
            }

    # 未知错误
    return {
        "error_type": error_type,
        "severity": "low",
        "recoverable": False,
        "suggested_strategy": None,
        "reason": "未识别错误类型，无法确定恢复策略",
    }


def _extract_missing_key(message: str) -> str:
    """从 KeyError 消息中提取缺失的键名。

    Args:
        message: KeyError 的异常消息字符串。

    Returns:
        提取到的键名，最多30个字符。
    """
    import re
    # 匹配 'key' 格式
    match = re.search(r"'([^']+)'", message)
    if match:
        return match.group(1)
    # 匹配 "key" 格式
    match = re.search(r'"([^"]+)"', message)
    if match:
        return match.group(1)
    return message[:30]
