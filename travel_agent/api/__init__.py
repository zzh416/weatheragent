# travel_agent/api/__init__.py
"""FastAPI 异步任务 + SSE 流式模块"""
from .server import app, start_server
from .task_manager import TaskManager, get_task_manager

__all__ = ["app", "start_server", "TaskManager", "get_task_manager"]
