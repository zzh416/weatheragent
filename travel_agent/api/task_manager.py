# travel_agent/api/task_manager.py
"""异步任务管理器 — 任务生命周期 + SSE 事件队列"""

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from travel_agent.schema.request import PlanForm


class TaskContext:
    """单个任务的上下文 — 包含 SSE 事件队列和状态"""

    def __init__(self, task_id: str, query: str, user_id: str = "anonymous", form: PlanForm | None = None):
        """初始化任务上下文：存储 task_id、query、user_id，创建 SSE 事件队列并设置状态为 pending。"""
        self.task_id = task_id
        self.requested_at = datetime.now(timezone.utc)
        self.query = query
        self.user_id = user_id
        self.form = form
        self.queue: asyncio.Queue = asyncio.Queue()
        self.status = "pending"  # pending | running | done | error
        self.result = None
        self.error = None

    def emit(self, event_type: str, data: dict = None, message: str = ""):
        """向 SSE 队列推送事件。"""
        payload = {
            "type": event_type,
            "timestamp": datetime.now().isoformat(),
        }
        if message:
            payload["message"] = message
        if data:
            payload["data"] = data
        self.queue.put_nowait(payload)

    def log(self, message: str):
        """推送纯文本日志事件。"""
        self.emit("log", message=message)


class TaskManager:
    """全局任务管理器"""

    def __init__(self):
        """初始化空的任务字典，存储 task_id 到 TaskContext 的映射。"""
        self._tasks: dict[str, TaskContext] = {}

    def create(self, query: str, user_id: str = "anonymous", form: PlanForm | None = None) -> TaskContext:
        """用 uuid4 生成 task_id 并创建 TaskContext 注册到内部字典。"""
        task_id = uuid.uuid4().hex[:12]
        ctx = TaskContext(task_id, query, user_id, form)
        self._tasks[task_id] = ctx
        return ctx

    def get(self, task_id: str) -> Optional[TaskContext]:
        """用字典 get 按 task_id 查找已注册的 TaskContext。"""
        return self._tasks.get(task_id)

    async def stream_events(self, task_id: str):
        """SSE 事件生成器 — 从队列中消费事件并 yield。"""
        ctx = self.get(task_id)
        if ctx is None:
            yield {"event": "error", "data": json.dumps({"message": "任务不存在"}, ensure_ascii=False)}
            return

        yield {"event": "task_id", "data": json.dumps({"task_id": task_id, "status": ctx.status})}

        while True:
            if ctx.queue.empty() and ctx.status in ("done", "error"):
                data = {"result": ctx.result} if ctx.status == "done" else {"message": ctx.error}
                yield {"event": ctx.status, "data": json.dumps({"data": data}, ensure_ascii=False)}
                return
            try:
                event = await asyncio.wait_for(ctx.queue.get(), timeout=10)
                yield {"event": event["type"], "data": json.dumps(event, ensure_ascii=False)}
                if event["type"] in ("done", "error"):
                    return
            except asyncio.TimeoutError:
                yield {"comment": "heartbeat"}


_task_manager: Optional[TaskManager] = None


def get_task_manager() -> TaskManager:
    """用单例模式获取全局 TaskManager 实例。"""
    global _task_manager
    if _task_manager is None:
        _task_manager = TaskManager()
    return _task_manager
