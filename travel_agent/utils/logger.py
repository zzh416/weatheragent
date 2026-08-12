# travel_agent/utils/logger.py
"""Agent 日志系统 — 控制台输出 + 内存缓冲（供 UI 读取）"""

import time
import json
import sys
from datetime import datetime
from typing import Any, Optional
from collections import deque

# 最多保留 500 条日志在内存中
_MAX_LOG_EVENTS = 500

# 全局日志事件缓冲（供 Streamlit UI 轮询读取）
LOG_EVENTS: deque = deque(maxlen=_MAX_LOG_EVENTS)


def _timestamp() -> str:
    """返回当前时间的格式化字符串（HH:MM:SS）。"""
    return datetime.now().strftime("%H:%M:%S")


def _elapsed(start: float) -> str:
    """计算从 start 时间戳到现在的耗时，返回格式化字符串。"""
    return f"{time.time() - start:.2f}s"


class AgentLogger:
    """Agent 结构化日志器

    用法:
        logger = AgentLogger("WeatherAgent")
        logger.start("查询天气", destination="东京")
        logger.llm_call("weather_current", args={"city": "Tokyo"}, elapsed=2.3)
        logger.skill_result("weather_current", data={...}, elapsed=0.5)
        logger.done("天气查询完成", data={...}, elapsed=5.0)
    """

    def __init__(self, tag: str = "Agent"):
        """初始化日志标签和空计时器字典，用于标识 Agent 名称和测量步骤耗时。"""
        self.tag = tag
        self._timers: dict[str, float] = {}

    # ---- 内部 ----

    def _emit(self, level: str, message: str, data: Any = None, **kwargs) -> None:
        """将日志事件输出到控制台（带颜色）并写入全局缓冲供 UI 读取。"""
        ts = _timestamp()
        elapsed = kwargs.pop("elapsed", None)

        # 控制台输出
        level_colors = {
            "START": "\033[36m",    # 青色
            "LLM": "\033[33m",      # 黄色
            "SKILL": "\033[35m",    # 紫色
            "DATA": "\033[32m",     # 绿色
            "DONE": "\033[1;32m",   # 粗绿
            "ERROR": "\033[1;31m",  # 粗红
            "INFO": "\033[0m",      # 默认
        }
        color = level_colors.get(level, "\033[0m")
        reset = "\033[0m"

        elapsed_str = f" [{elapsed}]" if elapsed else ""
        # 用 ▶ 前缀标识步骤，用 └ 前缀标识子步骤
        prefix = "  ▶" if level in ("START", "DONE") else "   └"

        line = f"{color}{ts} {prefix} [{self.tag}][{level}]{elapsed_str} {message}{reset}"
        print(line, file=sys.stderr, flush=True)

        # 数据详情的缩进打印
        if data is not None:
            self._print_data(data)

        # 存入全局缓冲（供 UI 读取）
        event = {
            "timestamp": ts,
            "tag": self.tag,
            "level": level,
            "message": message,
            "elapsed": elapsed,
        }
        if isinstance(data, dict):
            event["data"] = data
        elif isinstance(data, str) and len(data) < 500:
            event["data"] = data
        LOG_EVENTS.append(event)

    def _print_data(self, data: Any, indent: int = 6) -> None:
        """格式化打印数据到 stderr，限制输出长度防止刷屏。"""
        prefix = " " * indent
        if isinstance(data, dict):
            s = json.dumps(data, ensure_ascii=False, indent=2)
            # 限制输出行数
            lines = s.split("\n")
            if len(lines) > 15:
                s = "\n".join(lines[:15]) + f"\n{prefix}... (truncated, total {len(lines)} lines)"
            for line in s.split("\n"):
                print(f"{prefix}{line}", file=sys.stderr, flush=True)
        elif isinstance(data, str):
            if len(data) > 300:
                data = data[:300] + "..."
            for line in data.split("\n"):
                print(f"{prefix}{line}", file=sys.stderr, flush=True)
        else:
            print(f"{prefix}{data}", file=sys.stderr, flush=True)

    # ---- 计时器 ----

    def timer_start(self, name: str) -> None:
        """启动指定名称的计时器。"""
        self._timers[name] = time.time()

    def timer_end(self, name: str) -> float:
        """结束指定名称的计时器，返回耗时（秒）。"""
        start = self._timers.pop(name, time.time())
        return time.time() - start

    # ---- 日志级别方法 ----

    def start(self, message: str, **kwargs) -> None:
        """Agent/步骤开始"""
        self.timer_start("_step")
        data = kwargs if kwargs else None
        self._emit("START", message, data)

    def llm_call(self, message: str, **kwargs) -> None:
        """LLM 调用日志"""
        elapsed = kwargs.pop("elapsed", None) or self.timer_end("_llm")
        self.timer_start("_llm")
        data = kwargs if kwargs else None
        self._emit("LLM", message, data, elapsed=elapsed)

    def skill(self, message: str, **kwargs) -> None:
        """Skill 执行日志"""
        self._emit("SKILL", message, **kwargs)

    def skill_result(self, skill_name: str, data: Any = None, elapsed: Optional[float] = None) -> None:
        """Skill 返回结果"""
        self._emit("DATA", f"{skill_name} 结果", data, elapsed=elapsed)

    def data(self, message: str, data: Any = None) -> None:
        """数据日志"""
        self._emit("DATA", message, data)

    def done(self, message: str, data: Any = None) -> None:
        """步骤完成"""
        elapsed = self.timer_end("_step")
        elapsed_str = f"{elapsed:.2f}s"
        self._emit("DONE", f"{message} ({elapsed_str})", data, elapsed=elapsed_str)

    def error(self, message: str, error: Any = None) -> None:
        """错误日志"""
        data = {"error": str(error)} if error else None
        self._emit("ERROR", message, data)

    def info(self, message: str, **kwargs) -> None:
        """一般信息"""
        data = kwargs if kwargs else None
        self._emit("INFO", message, data)


def get_logger(tag: str = "Agent") -> AgentLogger:
    """获取或创建 logger 实例"""
    return AgentLogger(tag)
