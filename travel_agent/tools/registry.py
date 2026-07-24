# travel_agent/tools/registry.py
"""ToolRegistry — 工具注册/查找/获取 tool_definitions"""

from typing import Optional, Any
from .base import BaseTool, ToolMeta


class ToolRegistry:
    """管理所有 Tool 实例的注册表

    用法:
        registry = ToolRegistry()
        registry.register(CurrentWeatherTool(mcp_manager))
        tools = registry.get_tool_defs(["current_weather", "weather_forecast"])
    """

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """注册一个工具。"""
        self._tools[tool.name] = tool

    def register_many(self, tools: list[BaseTool]) -> None:
        """批量注册工具。"""
        for t in tools:
            self.register(t)

    def get(self, name: str) -> Optional[BaseTool]:
        """按名称获取工具"""
        return self._tools.get(name)

    def list_names(self) -> list[str]:
        """列出所有已注册的工具名称。"""
        return list(self._tools.keys())

    def get_tool_defs(self, names: Optional[list[str]] = None) -> list[dict]:
        """获取工具定义列表（给 LLM Function Calling 用）。

        Args:
            names: 需要获取定义的工具名称列表，默认为全部。

        Returns:
            OpenAI Function Calling 工具定义列表。
        """
        if names is None:
            names = self.list_names()
        defs = []
        for name in names:
            tool = self._tools.get(name)
            if tool:
                defs.append(tool.to_tool_def())
        return defs

    def get_tool_meta(self, name: str) -> Optional[ToolMeta]:
        """获取工具元数据。

        Args:
            name: 工具名称。

        Returns:
            工具元数据，不存在时返回 None。
        """
        tool = self._tools.get(name)
        if tool:
            return tool.meta
        return None

    async def execute(self, name: str, arguments: dict) -> Any:
        """执行指定工具。

        Args:
            name: 工具名称。
            arguments: 调用参数。

        Returns:
            工具执行结果数据或错误字典。
        """
        tool = self._tools.get(name)
        if not tool:
            return {"error": f"Tool '{name}' not found in registry"}
        result = await tool.execute(arguments)
        if result.success:
            return result.data
        return {"error": result.error}

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools
