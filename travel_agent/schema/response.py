# travel_agent/schema/response.py
"""统一响应模型"""

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class StandardResponse:
    """所有 Agent / Coordinator 的统一输出格式

    Attributes:
        status: "success" | "partial" | "failed"
        data: 业务数据（旅行计划等）
        reasoning: 决策理由 / 规划思路
        sources: 数据来源列表（如 ["weather_mcp", "hotel_mcp"]）
        trace: Agent 调用链追踪信息
    """
    status: str = "success"
    data: Any = None
    reasoning: str = ""
    sources: list[str] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    error: Optional[str] = None

    def to_dict(self) -> dict:
        """将 StandardResponse 转为字典。"""
        return {
            "status": self.status,
            "data": self.data,
            "reasoning": self.reasoning,
            "sources": self.sources,
            "trace": self.trace,
            "error": self.error,
        }


@dataclass
class EvaluationResult:
    """EvaluatorAgent 输出的质量评估结果

    Attributes:
        score: 0-100 总分
        passed: 是否通过阈值
        checks: 各项检查结果
        suggestions: 改进建议
    """
    score: int = 0
    passed: bool = False
    checks: dict = field(default_factory=dict)
    suggestions: list[str] = field(default_factory=list)

    CHECKS = [
        "time_conflict",       # 时间冲突检查
        "route_reasonability", # 路线合理性检查
        "weather_risk",        # 天气风险评估
        "budget_overrun",      # 预算检查
        "opening_hours",       # 营业时间检查
    ]

    def to_dict(self) -> dict:
        """将 EvaluationResult 转为字典。"""
        return {
            "score": self.score,
            "passed": self.passed,
            "checks": self.checks,
            "suggestions": self.suggestions,
        }
