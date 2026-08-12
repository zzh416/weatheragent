# travel_agent/llm/client.py
"""LLM 客户端 — 统一封装 Qwen-Plus 调用（含日志）"""

import time
import threading
from typing import Optional
from openai import OpenAI

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

# 全局客户端单例
_client: OpenAI = None

# 并发限流：最多 3 个 LLM 调用同时进行，防止触发 API 限流
_llm_semaphore = threading.Semaphore(7)


def get_client() -> OpenAI:
    """获取或创建全局 OpenAI 客户端单例。"""
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=LLM_API_KEY,
            base_url=LLM_BASE_URL,
            timeout=60.0,
        )
    return _client


def _log_llm(func_name: str, messages: list[dict], temperature: float, **kwargs) -> None:
    """记录 LLM 调用信息"""
    from ..utils.logger import get_logger
    logger = get_logger("LLM")

    # 提取最后一条 user message 做摘要
    last_msg = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            last_msg = m.get("content", "")
            break
    preview = last_msg[:120].replace("\n", " ") + ("..." if len(last_msg) > 120 else "")

    # 计算消息 token 估算
    total_chars = sum(len(m.get("content", "")) for m in messages)
    logger.llm_call(
        f"{func_name} | temp={temperature} | ~{total_chars} chars",
        preview=preview,
    )


def _log_llm_result(func_name: str, elapsed: float, resp, label: str = "") -> None:
    """记录 LLM 返回结果"""
    from ..utils.logger import get_logger
    logger = get_logger("LLM")

    content = ""
    tool_calls = 0
    try:
        msg = resp.choices[0].message
        if msg.content:
            content = msg.content[:300].replace("\n", " ")
        if msg.tool_calls:
            tool_calls = len(msg.tool_calls)
            tools_info = [f"{t.function.name}({t.function.arguments[:80]})" for t in msg.tool_calls]
            content = "; ".join(tools_info)
    except Exception:
        content = "(parse error)"

    extra = f" | {label}" if label else ""
    logger.llm_call(
        f"{func_name} 返回{extra} | {elapsed:.1f}s | tool_calls={tool_calls}",
        response=content,
    )


def call_llm(
    messages: list[dict],
    temperature: float = 0.3,
    model: Optional[str] = None,
    stream: bool = False,
):
    """纯文本 LLM 调用（不带工具）。stream=True 返回生成器。"""
    from ..utils.logger import get_logger
    logger = get_logger("LLM")

    _log_llm("call_llm", messages, temperature)
    t0 = time.time()

    with _llm_semaphore:
        client = get_client()
        resp = client.chat.completions.create(
            model=model or LLM_MODEL,
            messages=messages,
            temperature=temperature,
            stream=stream,
        )

    if stream:
        def _chunk_generator():
            for chunk in resp:
                delta = chunk.choices[0].delta
                if delta.content:
                    yield delta.content
        return _chunk_generator()

    elapsed = time.time() - t0
    content = ""
    try:
        content = resp.choices[0].message.content or ""
    except Exception:
        pass
    _log_llm_result("call_llm", elapsed, resp)
    logger.data("LLM 回复", content[:500] if content else "(empty)")

    return resp


def call_llm_stream(messages: list[dict], temperature: float = 0.3, model: Optional[str] = None):
    """流式 LLM 调用 — 返回逐 chunk 生成器。"""
    return call_llm(messages, temperature, model, stream=True)


def call_llm_with_tools(
    messages: list[dict],
    tools: list[dict],
    temperature: float = 0.3,
    model: Optional[str] = None,
    tool_choice: str = "auto",
):
    """带工具定义的 LLM 调用

    Returns:
        OpenAI ChatCompletion 响应对象。
    """
    from ..utils.logger import get_logger
    logger = get_logger("LLM")

    tool_names = [t.get("function", {}).get("name", "?") for t in tools]
    _log_llm(f"call_llm_with_tools", messages, temperature, tools=tool_names)
    t0 = time.time()

    with _llm_semaphore:
        client = get_client()
        resp = client.chat.completions.create(
            model=model or LLM_MODEL,
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            temperature=temperature,
        )

    elapsed = time.time() - t0
    _log_llm_result("call_llm_with_tools", elapsed, resp)

    return resp


def call_llm_json(
    messages: list[dict],
    temperature: float = 0.3,
    model: Optional[str] = None,
):
    """JSON 模式 LLM 调用（用于结构化数据提取）

    Returns:
        OpenAI ChatCompletion 响应对象。
    """
    from ..utils.logger import get_logger
    logger = get_logger("LLM")

    _log_llm("call_llm_json", messages, temperature)
    t0 = time.time()

    with _llm_semaphore:
        client = get_client()
        resp = client.chat.completions.create(
            model=model or LLM_MODEL,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"},
        )

    elapsed = time.time() - t0
    try:
        content = resp.choices[0].message.content or ""
    except Exception:
        content = ""
    _log_llm_result("call_llm_json", elapsed, resp)
    logger.data("LLM JSON 回复", content[:500] if content else "(empty)")

    return resp
