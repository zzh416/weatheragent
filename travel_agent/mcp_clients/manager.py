# travel_agent/mcp_clients/manager.py
"""MCP Client 生命周期管理"""

import asyncio
import json
import os
import atexit
import subprocess as _sp
from typing import Any, Optional

from .config import MCP_SERVER_CONFIGS


# 退出时强制杀所有 MCP 子进程
def _kill_mcp_children() -> None:
    """退出时强制终止所有 MCP 子进程。"""
    try:
        if os.name == 'nt':
            _sp.run('wmic process where "name=\'python.exe\' and commandline like \'%mcp_servers%\'" call terminate',
                    shell=True, capture_output=True, timeout=5)
    except Exception:
        pass
atexit.register(_kill_mcp_children)


class MCPClientManager:
    """管理 MCP Client 的连接和工具调用"""

    def __init__(self, enabled_servers: Optional[list[str]] = None):
        """初始化并存储启用的服务器白名单、会话字典、传输上下文和失败集合。"""
        self._enabled = enabled_servers
        self._sessions: dict[str, Any] = {}
        self._transports: dict[str, tuple] = {}
        self._failed: set = set()

    @property
    def active_servers(self) -> list[str]:
        """获取当前启用的 MCP Server 名称列表。"""
        available = []
        for name, cfg in MCP_SERVER_CONFIGS.items():
            if not cfg.get("enabled", False):
                continue
            if self._enabled is not None and name not in self._enabled:
                continue
            available.append(name)
        return available

    async def connect_all(self, server_names: Optional[list[str]] = None) -> dict:
        """连接所有可用的 MCP Server，返回已连接的 session 字典。"""
        names = server_names or self.active_servers
        names = [n for n in names if n not in self._sessions and n not in self._failed]
        if not names:
            return self._sessions

        tasks = [self._connect_one(name) for name in names]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for name, result in zip(names, results):
            if isinstance(result, Exception):
                print(f"[MCPManager] {name} 连接失败: {result}")
                self._failed.add(name)
            elif result is not None:
                self._sessions[name] = result
        return self._sessions

    async def _connect_one(self, server_name: str):
        """连接单个 MCP Server。

        Args:
            server_name: MCP Server 名称。

        Returns:
            成功返回 session 对象，失败返回 None。
        """
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        cfg = MCP_SERVER_CONFIGS.get(server_name)
        if not cfg or not cfg.get("enabled", False):
            return None

        try:
            env = {**os.environ, **(cfg.get("env") or {})}
            params = StdioServerParameters(
                command=cfg["command"], args=cfg["args"], env=env if env else None,
            )

            transport_ctx = stdio_client(params)
            read, write = await transport_ctx.__aenter__()
            session_ctx = ClientSession(read, write)
            session = await session_ctx.__aenter__()
            await session.initialize()

            self._transports[server_name] = (transport_ctx, session_ctx, session)

            try:
                tools_result = await session.list_tools()
                if hasattr(tools_result, 'tools'):
                    print(f"[MCPManager] {server_name} 已连接, 工具: {[t.name for t in tools_result.tools]}")
            except Exception:
                pass
            return session
        except Exception as e:
            print(f"[MCPManager] {server_name} 连接失败: {e}")
            self._failed.add(server_name)
            return None

    async def call_tool(self, server_name: str, tool_name: str, arguments: dict) -> Any:
        """调用指定 MCP Server 的工具。

        Args:
            server_name: MCP Server 名称。
            tool_name: 工具名称。
            arguments: 调用参数。

        Returns:
            工具执行结果。
        """
        cfg = MCP_SERVER_CONFIGS.get(server_name, {})
        if not cfg.get("enabled", False):
            return {"error": f"MCP Server '{server_name}' 不可用"}

        session = self._sessions.get(server_name)
        if not session:
            return {"error": f"MCP Server '{server_name}' 不可用"}

        try:
            result = await session.call_tool(tool_name, arguments)
            if hasattr(result, 'isError') and result.isError:
                error_text = ""
                if hasattr(result, 'content') and result.content:
                    for item in result.content:
                        if hasattr(item, 'text'):
                            error_text += item.text
                return {"error": error_text or f"{tool_name} 返回错误"}
            if hasattr(result, 'content') and result.content:
                texts = []
                for item in result.content:
                    if hasattr(item, 'text'):
                        text = item.text
                        try:
                            return json.loads(text)
                        except (json.JSONDecodeError, TypeError):
                            texts.append(text)
                    else:
                        texts.append(str(item))
                return "\n".join(texts) if len(texts) == 1 else texts
            return str(result)
        except Exception as e:
            return {"error": f"调用 {tool_name} 失败: {str(e) or type(e).__name__}"}

    def close(self) -> None:
        """释放引用，子进程由 atexit 处理。"""
        self._sessions.clear()
        self._transports.clear()

    async def cleanup(self) -> None:
        """主动清理所有 MCP 连接（在事件循环还活着时调用）。"""
        for name, (transport_ctx, session_ctx, session) in list(self._transports.items()):
            try:
                await session_ctx.__aexit__(None, None, None)
            except Exception:
                pass
            try:
                await transport_ctx.__aexit__(None, None, None)
            except Exception:
                pass
        self._sessions.clear()
        self._transports.clear()


_default_manager: Optional[MCPClientManager] = None

def get_manager() -> MCPClientManager:
    """获取或创建全局 MCPClientManager 单例。"""
    global _default_manager
    if _default_manager is None:
        _default_manager = MCPClientManager()
    return _default_manager
