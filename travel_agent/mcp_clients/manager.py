# travel_agent/mcp_clients/manager.py
"""MCP Client 生命周期管理"""

import asyncio
import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

from .config import MCP_SERVER_CONFIGS

logger = logging.getLogger(__name__)


@dataclass
class _Connection:
    task: asyncio.Task
    ready: asyncio.Future
    stop: asyncio.Event


class MCPClientManager:
    """管理 MCP Client 的连接和工具调用"""

    def __init__(self, enabled_servers: Optional[list[str]] = None):
        self._enabled = enabled_servers
        self._sessions: dict[str, Any] = {}
        self._connections: dict[str, _Connection] = {}
        self._failed: set = set()

    @property
    def connected_servers(self) -> tuple[str, ...]:
        """返回当前已经建立会话的 MCP 服务。"""
        return tuple(self._sessions)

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
        ready_connections = []
        for name in names:
            if name in self._failed or not MCP_SERVER_CONFIGS.get(name, {}).get("enabled"):
                continue
            connection = self._connections.get(name)
            if connection is None:
                ready = asyncio.get_running_loop().create_future()
                stop = asyncio.Event()
                task = asyncio.create_task(self._run_connection(name, ready, stop), name=f"mcp:{name}")
                connection = self._connections[name] = _Connection(task, ready, stop)
            ready_connections.append(asyncio.shield(connection.ready))
        if ready_connections:
            await asyncio.gather(*ready_connections)
        return self._sessions

    async def _run_connection(self, server_name: str, ready: asyncio.Future, stop: asyncio.Event) -> None:
        """在同一个任务中进入及退出 MCP 的 AnyIO 作用域。"""
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client

            cfg = MCP_SERVER_CONFIGS[server_name]
            env = {**os.environ, **(cfg.get("env") or {})}
            params = StdioServerParameters(
                command=cfg["command"], args=cfg["args"], env=env if env else None,
            )

            async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
                await asyncio.wait_for(session.initialize(), timeout=30)
                self._sessions[server_name] = session
                logger.info("%s 已连接", server_name, extra={"event": "mcp_connected"})
                ready.set_result(None)
                await stop.wait()
        except Exception as e:
            logger.warning("%s 连接失败 (%s)", server_name, type(e).__name__, extra={"event": "mcp_connect_failed"})
            self._failed.add(server_name)
        finally:
            self._sessions.pop(server_name, None)
            if not ready.done():
                ready.set_result(None)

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
            logger.info("%s/%s 开始调用", server_name, tool_name, extra={"event": "mcp_tool_called"})
            result = await session.call_tool(tool_name, arguments)
            if hasattr(result, 'isError') and result.isError:
                logger.warning("%s/%s 返回错误", server_name, tool_name, extra={"event": "mcp_tool_failed"})
                error_text = ""
                if hasattr(result, 'content') and result.content:
                    for item in result.content:
                        if hasattr(item, 'text'):
                            error_text += item.text
                return {"error": error_text or f"{tool_name} 返回错误"}
            logger.info("%s/%s 调用完成", server_name, tool_name, extra={"event": "mcp_tool_completed"})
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
            logger.warning("%s/%s 调用失败 (%s)", server_name, tool_name, type(e).__name__,
                           extra={"event": "mcp_tool_failed"})
            return {"error": f"调用 {tool_name} 失败: {str(e) or type(e).__name__}"}

    def close(self) -> None:
        """通知已启动的连接任务释放各自的子进程。"""
        self._sessions.clear()
        for connection in self._connections.values():
            if connection.ready.done():
                connection.stop.set()
            else:
                connection.task.cancel()
                connection.ready.cancel()

    async def cleanup(self) -> None:
        """主动清理所有 MCP 连接（在事件循环还活着时调用）。"""
        self.close()
        if self._connections:
            await asyncio.gather(*(connection.task for connection in self._connections.values()), return_exceptions=True)
            self._connections.clear()


_default_manager: Optional[MCPClientManager] = None

def get_manager() -> MCPClientManager:
    """获取或创建全局 MCPClientManager 单例。"""
    global _default_manager
    if _default_manager is None:
        _default_manager = MCPClientManager()
    return _default_manager
