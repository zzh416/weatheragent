# travel_agent/tools/base.py
"""Tool 抽象层 — 薄封装，只调用 MCP，不含业务逻辑"""

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ToolMeta:
    """工具元数据"""
    name: str
    description: str
    parameters: dict = field(default_factory=lambda: {"type": "object", "properties": {}, "required": []})
    mcp_server: str = ""       # 关联的 MCP Server 名称
    mcp_tool_name: str = ""    # MCP Server 端的实际工具名

    def to_openai_tool_def(self) -> dict:
        """转为 OpenAI Function Calling 工具定义"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            }
        }


@dataclass
class ToolResult:
    """工具执行结果"""
    success: bool
    data: Any = None
    error: Optional[str] = None


class BaseTool:
    """所有 Tool 的基类

    每个 Tool 是 MCP 调用的薄封装：
    - 只做参数校验 + MCP 调用 + 返回原始数据
    - 不包含 LLM 调用或业务逻辑
    """

    name: str = ""
    description: str = ""
    mcp_server: str = ""
    mcp_tool_name: str = ""

    def __init__(self, mcp_manager=None):
        self.mcp_manager = mcp_manager

    @property
    def meta(self) -> ToolMeta:
        """获取工具的元数据。"""
        return ToolMeta(
            name=self.name,
            description=self.description,
            mcp_server=self.mcp_server,
            mcp_tool_name=self.mcp_tool_name or self.name,
        )

    def to_tool_def(self) -> dict:
        """子类可覆写以提供参数 schema"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {"type": "object", "properties": {}, "required": []},
            }
        }

    def validate(self, arguments: dict) -> Optional[str]:
        """校验参数，返回错误信息或 None。子类可覆写。"""
        return None

    async def execute(self, arguments: dict) -> ToolResult:
        """执行工具（调用 MCP Server）"""
        if not self.mcp_manager:
            return ToolResult(success=False, error="MCP manager not configured")

        # 参数校验
        err = self.validate(arguments)
        if err:
            return ToolResult(success=False, error=err)

        # 调用 MCP
        try:
            result = await self.mcp_manager.call_tool(
                self.mcp_server,
                self.mcp_tool_name or self.name,
                arguments
            )
            return ToolResult(success=True, data=result)
        except Exception as e:
            return ToolResult(success=False, error=str(e))
