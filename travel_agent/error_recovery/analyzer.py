# error_recovery/analyzer.py
"""基础错误分析器 — 只分析不修复"""

from typing import Optional

from .models import ErrorType, ErrorRecord, AnalysisResult
from .collector import get_collector


class ErrorAnalyzer:
    """错误分析器

    分析单个 ErrorRecord：
    - 分类错误类型
    - 推断根因
    - 给出修复建议

    注意：当前阶段不实现自动修复，仅输出分析结果。
    """

    def analyze(self, record: ErrorRecord) -> AnalysisResult:
        """分析一个错误记录"""
        err_type = (
            record.error_type if isinstance(record.error_type, ErrorType)
            else ErrorType(record.error_type)
        )

        # 根据异常类型匹配分析策略
        exc_name = record.exception_type
        msg = record.message.lower()

        if exc_name == "KeyError":
            return self._analyze_key_error(record)
        elif exc_name in ("TypeError", "ValueError", "AttributeError"):
            return self._analyze_type_error(record)
        elif "jsondecode" in exc_name.lower() or "jsondecode" in msg:
            return self._analyze_json_error(record)
        elif exc_name == "TimeoutError" or "asyncio.TimeoutError" in exc_name:
            return self._analyze_timeout(record)
        elif exc_name == "CancelledError" or "asyncio.CancelledError" in exc_name:
            return self._analyze_cancelled(record)
        elif err_type == ErrorType.MCP_ERROR:
            return self._analyze_mcp_error(record)
        elif err_type == ErrorType.LLM_ERROR:
            return self._analyze_llm_error(record)
        elif err_type == ErrorType.SKILL_ERROR:
            return self._analyze_skill_error(record)
        else:
            return self._analyze_generic(record)

    def analyze_session(self) -> list[AnalysisResult]:
        """分析当前会话的所有错误记录。"""
        collector = get_collector()
        records = collector.get_session_errors()
        return [self.analyze(r) for r in records]

    def get_session_summary(self) -> dict:
        """获取当前会话的错误摘要，按类型/Agent/Skill 分组统计。"""
        collector = get_collector()
        records = collector.get_session_errors()

        if not records:
            return {"total_errors": 0, "by_type": {}, "by_agent": {}, "by_skill": {}}

        by_type = {}
        by_agent = {}
        by_skill = {}
        for r in records:
            et = r.error_type if isinstance(r.error_type, str) else r.error_type.value
            by_type[et] = by_type.get(et, 0) + 1
            if r.agent_name:
                by_agent[r.agent_name] = by_agent.get(r.agent_name, 0) + 1
            if r.skill_name:
                by_skill[r.skill_name] = by_skill.get(r.skill_name, 0) + 1

        return {
            "total_errors": len(records),
            "by_type": by_type,
            "by_agent": by_agent,
            "by_skill": by_skill,
        }

    # ---- 内部分析方法 ----

    def _analyze_key_error(self, record: ErrorRecord) -> AnalysisResult:
        missing_key = record.message.split("'")[1] if "'" in record.message else "未知字段"
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.VALIDATION_ERROR,
            root_cause=f"缺少必要字段 '{missing_key}'",
            suggestion=f"在 {record.agent_name or record.skill_name or '代码'} 中增加对 '{missing_key}' 字段的空值检查和默认值",
            severity="medium",
            can_auto_fix=True,
            auto_fix_strategy=f"使用 .get('{missing_key}', default_value) 代替直接访问 [{missing_key}]",
        )

    def _analyze_type_error(self, record: ErrorRecord) -> AnalysisResult:
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.VALIDATION_ERROR,
            root_cause=f"数据类型不匹配: {record.message[:200]}",
            suggestion="检查传入数据的类型，确保符合预期（如 dict vs AgentResult）",
            severity="medium",
            can_auto_fix=False,
        )

    def _analyze_json_error(self, record: ErrorRecord) -> AnalysisResult:
        # 判断是 LLM 返回了非 JSON 还是输入解析失败
        if "llm" in record.message.lower() or record.skill_name in ("knowledge_query", "itinerary_generate"):
            root = "LLM 返回了非 JSON 格式的内容"
            suggestion = "使用 call_llm_json 确保 response_format='json_object'；或在解析前用 try/except + 正则提取"
        else:
            root = "JSON 数据解析失败"
            suggestion = "检查输入数据的格式，确保是合法的 JSON 字符串"
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.VALIDATION_ERROR,
            root_cause=root,
            suggestion=suggestion,
            severity="medium",
            can_auto_fix=True,
            auto_fix_strategy="增加 try/except json.JSONDecodeError 并返回默认值",
        )

    def _analyze_timeout(self, record: ErrorRecord) -> AnalysisResult:
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.TIMEOUT_ERROR,
            root_cause=f"操作超时: {record.agent_name or record.skill_name}",
            suggestion="增加超时重试机制（exponential backoff）；检查 MCP Server 或 LLM API 是否响应缓慢",
            severity="high",
            can_auto_fix=True,
            auto_fix_strategy="使用 asyncio.wait_for + retry 装饰器",
        )

    def _analyze_cancelled(self, record: ErrorRecord) -> AnalysisResult:
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.CANCELLED_ERROR,
            root_cause="任务被取消（MCP 连接失败导致 anyio cancel scope 泄漏）",
            suggestion="检查 MCP Server 是否正确启动；所有 API Key 是否已配置；使用独立线程隔离 MCP 连接",
            severity="high",
            can_auto_fix=False,
        )

    def _analyze_mcp_error(self, record: ErrorRecord) -> AnalysisResult:
        msg = record.message
        if "缺少 api key" in msg.lower() or "不可用（缺少" in msg:
            root = "MCP Server 缺少必要的 API Key"
            suggestion = "在环境变量中配置对应的 API Key（如 OPENWEATHER_API_KEY, SERPAPI_API_KEY）"
        elif "connection" in msg.lower() or "closed" in msg.lower():
            root = "MCP Server 连接失败"
            suggestion = "检查 MCP Server 进程是否正确启动，或使用 LLM 降级方案"
        else:
            root = f"MCP 错误: {msg[:200]}"
            suggestion = "检查 MCP Server 状态和配置"
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.MCP_ERROR,
            root_cause=root,
            suggestion=suggestion,
            severity="high",
            can_auto_fix=False,
        )

    def _analyze_llm_error(self, record: ErrorRecord) -> AnalysisResult:
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.LLM_ERROR,
            root_cause=f"LLM API 调用失败: {record.message[:200]}",
            suggestion="检查 API Key 有效性、网络连接、rate limit；考虑使用降级模型或增加重试",
            severity="critical",
            can_auto_fix=True,
            auto_fix_strategy="使用 retry + fallback model 策略",
        )

    def _analyze_skill_error(self, record: ErrorRecord) -> AnalysisResult:
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.SKILL_ERROR,
            root_cause=f"Skill 执行失败: {record.message[:200]}",
            suggestion=f"检查 {record.skill_name} 脚本的依赖和输入参数",
            severity="medium",
            can_auto_fix=False,
        )

    def _analyze_generic(self, record: ErrorRecord) -> AnalysisResult:
        return AnalysisResult(
            error_id=record.error_id,
            error_type=ErrorType.UNKNOWN_ERROR,
            root_cause=f"未分类错误: {record.message[:200]}",
            suggestion="查看详细 traceback 以确定根因",
            severity="low",
            can_auto_fix=False,
        )


# 全局单例
_analyzer: Optional[ErrorAnalyzer] = None


def get_analyzer() -> ErrorAnalyzer:
    """获取全局 ErrorAnalyzer 单例。"""
    global _analyzer
    if _analyzer is None:
        _analyzer = ErrorAnalyzer()
    return _analyzer
