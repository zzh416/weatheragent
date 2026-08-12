# travel_agent/api/server.py
"""FastAPI 服务 — POST 提交任务 + GET SSE 流式 + 静态页面"""

import asyncio
import json
import sys
from pathlib import Path

# 确保项目路径
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from .task_manager import get_task_manager

app = FastAPI(title="AI 旅行智能助手 API", version="3.0")

# 静态文件
_static_dir = _PROJECT_ROOT / "static"
if _static_dir.is_dir():
    import os as _os
    app.mount("/static", StaticFiles(directory=_os.fspath(_static_dir)), name="static")


class PlanRequest(BaseModel):
    query: str


class AuthRequest(BaseModel):
    username: str
    password: str


@app.get("/api/locations")
async def get_locations():
    """返回地点数据 JSON。"""
    loc_path = _PROJECT_ROOT / "static" / "locations.json"
    if loc_path.is_file():
        import json as _j
        return _j.loads(loc_path.read_text(encoding="utf-8"))
    return {}


@app.get("/", response_class=HTMLResponse)
async def index():
    """用路径读取返回静态首页 index.html 内容。"""
    index_path = _PROJECT_ROOT / "static" / "index.html"
    if index_path.is_file():
        return index_path.read_text(encoding="utf-8")
    return "<h1>前端页面未找到，请访问 /docs 查看 API 文档</h1>"


@app.post("/api/auth/register")
async def register(req: AuthRequest):
    """注册新用户。"""
    if len(req.username) < 2 or len(req.password) < 4:
        raise HTTPException(400, "用户名至少2位，密码至少4位")
    from travel_agent.auth import hash_password
    from travel_agent.memory import MemoryManager
    mm = MemoryManager()
    user_id = mm.store.register_user(req.username, hash_password(req.password))
    if not user_id:
        raise HTTPException(409, "用户名已存在")
    from travel_agent.auth import create_token
    return {"user_id": user_id, "username": req.username, "token": create_token(user_id)}


@app.post("/api/auth/login")
async def login(req: AuthRequest):
    """用户登录。"""
    from travel_agent.auth import verify_password, create_token
    from travel_agent.memory import MemoryManager
    mm = MemoryManager()
    user = mm.store.authenticate_user(req.username)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "用户名或密码错误")
    return {"user_id": user["user_id"], "username": req.username, "token": create_token(user["user_id"])}


@app.post("/api/plan")
async def submit_plan(req: PlanRequest, request: Request):
    """提交旅行规划任务，立即返回 task_id。"""
    if not req.query.strip():
        raise HTTPException(400, "查询内容不能为空")

    # 从 JWT 提取 user_id（可选，未登录也能用）
    from travel_agent.auth import get_user_id_from_request
    try:
        user_id = get_user_id_from_request(request)
    except HTTPException:
        user_id = "anonymous"

    tm = get_task_manager()
    ctx = tm.create(req.query.strip(), user_id)

    # 异步启动规划任务（不阻塞响应）
    asyncio.create_task(_run_plan(ctx))

    return {"task_id": ctx.task_id, "status": ctx.status}


@app.get("/api/plan/{task_id}/stream")
async def stream_plan(task_id: str):
    """SSE 流式端点 — 实时推送规划过程。"""
    tm = get_task_manager()
    ctx = tm.get(task_id)
    if ctx is None:
        raise HTTPException(404, "任务不存在")

    async def event_generator():
        """遍历 TaskManager 的 SSE 事件流，逐条 yield 给 EventSourceResponse；异常时推送 error 事件。"""
        try:
            async for event in tm.stream_events(task_id):
                yield event
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'message': f'SSE异常: {e}'})}\n\n"

    return EventSourceResponse(event_generator(), ping=5)


@app.get("/api/plan/{task_id}")
async def get_result(task_id: str):
    """查询任务结果。"""
    ctx = get_task_manager().get(task_id)
    if ctx is None:
        raise HTTPException(404, "任务不存在")
    return {
        "task_id": task_id,
        "status": ctx.status,
        "result": ctx.result,
        "error": ctx.error,
    }


async def _run_plan(ctx):
    """后台执行旅行规划任务。"""
    tm = get_task_manager()
    ctx.status = "running"

    try:
        from travel_agent.llm.client import get_client
        from travel_agent.mcp_clients.manager import MCPClientManager
        from travel_agent.agents.planner import PlannerAgent
        from travel_agent.utils.logger import LOG_EVENTS

        ctx.emit("log", message="正在初始化 LLM 和 MCP 服务...")

        llm = get_client()
        mcp = MCPClientManager()

        ctx.emit("log", message="正在连接外部服务...")
        connected = await mcp.connect_all()
        ctx.emit("log", message=f"MCP 已连接: {list(connected.keys())}")

        log_index = len(LOG_EVENTS)
        async def _flush_logs():
            nonlocal log_index
            while ctx.status == "running":
                while log_index < len(LOG_EVENTS):
                    entry = LOG_EVENTS[log_index]; log_index += 1
                    msg = entry.get("message", "")
                    if msg and not msg.startswith("LLM 回复") and not msg.startswith("LLM JSON"):
                        ctx.emit("log", message=msg[:200])
                await asyncio.sleep(0.3)
        log_task = asyncio.create_task(_flush_logs())

        def _on_stream_chunk(chunk: str):
            ctx.emit("stream", message=chunk)

        planner = PlannerAgent(llm_client=llm, mcp_manager=mcp)
        result = await planner.run(ctx.query, {
            "user_id": ctx.user_id,
            "stream_callback": _on_stream_chunk,
        })

        log_task.cancel()
        try:
            await log_task
        except asyncio.CancelledError:
            pass

        # 刷新剩余日志
        while log_index < len(LOG_EVENTS):
            entry = LOG_EVENTS[log_index]
            log_index += 1
            msg = entry.get("message", "")
            if msg:
                ctx.emit("log", message=msg[:200])

        if result.success:
            # === 偏好记忆保存 ===
            try:
                from travel_agent.memory import MemoryManager
                mm = MemoryManager()
                intent = (result.data or {}).get("intent", {})
                dest = intent.get("destination", "")
                final_answer = result.data.get("final_answer", "")

                if ctx.user_id != "anonymous":
                    # 1. 从备注提取显式偏好 (importance=5)
                    pref_keywords = ["喜欢", "偏好", "不要太", "不想", "希望", "带孩子", "老人",
                                     "不要", "不喜欢", "讨厌", "避免", "拒绝", "别", "勿"]
                    notes = ctx.query.split("，")
                    pref_text = ""
                    for note in notes:
                        note = note.strip()
                        if any(kw in note for kw in pref_keywords):
                            pref_text += note + "；"
                    if pref_text:
                        try:
                            mm.save_memory(ctx.user_id, "explicit_prefs", pref_text.strip("；"),
                                           memory_type="preference", importance=5)
                        except Exception:
                            pass

                    # 2. LLM 冲突检测：新旧偏好是否矛盾
                    if pref_text:
                        try:
                            from travel_agent.llm.client import call_llm_json
                            old = mm.get_all_memories(ctx.user_id)
                            old_text = "；".join(
                                m["memory_value"] for m in old
                                if m.get("memory_key") != "explicit_prefs"
                            )[:500]
                            if old_text:
                                resp = call_llm_json([
                                    {"role": "system", "content": (
                                        "对比用户新偏好和旧偏好。如果存在矛盾（如旧说'喜欢海边'，新说'不要海边'），"
                                        "返回需要删除的旧记忆 key 列表。返回JSON: {\"delete_keys\": [\"pref_xxx\", ...]}"
                                    )},
                                    {"role": "user", "content": (
                                        f"旧偏好: {old_text}\n新偏好: {pref_text}"
                                    )},
                                ], temperature=0.3)
                                parsed = json.loads(resp.choices[0].message.content)
                                for key in (parsed.get("delete_keys") or [])[:5]:
                                    try:
                                        mm.delete_memory(ctx.user_id, key)
                                    except Exception:
                                        pass
                        except Exception:
                            pass

                    # 3. LLM 补充隐性偏好 (importance=3)
                    if final_answer:
                        try:
                            from travel_agent.llm.client import call_llm_json
                            resp = call_llm_json([
                                {"role": "system", "content": (
                                    "从用户查询中提取1-2个隐性偏好（排除已明确说的）。"
                                    "返回JSON: {\"facts\": []}。没有则空列表。"
                                )},
                                {"role": "user", "content": (
                                    f"查询: {ctx.query}\n回答摘要: {final_answer[:800]}"
                                )},
                            ], temperature=0.3)
                            parsed = json.loads(resp.choices[0].message.content)
                            for fact in (parsed.get("facts") or [])[:2]:
                                mm.save_memory(ctx.user_id, f"pref_{abs(hash(fact))%10000}", fact, memory_type="preference", importance=3)
                        except Exception:
                            pass

            except Exception:
                pass  # 记忆保存失败不影响主流程

            data = result.data or {}
            final_answer = data.get("final_answer", "")
            ctx.result = {
                "answer": final_answer,
                "weather": _safe_dict(data.get("weather", {})),
                "attractions": _safe_dict(data.get("attractions", {})),
                "hotels": _safe_dict(data.get("hotels", {})),
                "schedule": _safe_dict(data.get("schedule", {})),
                "recommendation": _safe_dict(data.get("recommendation", {})),
                "evaluation": data.get("evaluation", {}),
                "elapsed": result.metadata.get("elapsed_seconds", 0),
            }
            ctx.status = "done"
            ctx.emit("done", data={"result": ctx.result})
        else:
            ctx.error = result.error or "未知错误"
            ctx.status = "error"
            ctx.emit("error", data={"message": ctx.error})

        try:
            await mcp.cleanup()
        except Exception:
            pass

    except Exception as e:
        ctx.status = "error"
        ctx.error = str(e)
        ctx.emit("error", data={"message": str(e)})


def _safe_dict(obj) -> dict:
    """安全提取数据为 dict。"""
    if obj is None:
        return {}
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            if hasattr(v, 'data'):
                clean[k] = _safe_dict(v.data)
            elif isinstance(v, dict):
                clean[k] = _safe_dict(v)
            elif isinstance(v, str) and len(v) > 5000:
                clean[k] = v[:5000] + "..."
            else:
                clean[k] = v
        return clean
    if hasattr(obj, 'data') and obj.data:
        return _safe_dict(obj.data)
    return {}


def start_server(host: str = "0.0.0.0", port: int = 8502):
    """用 uvicorn.run 启动 FastAPI 服务。"""
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="info")
