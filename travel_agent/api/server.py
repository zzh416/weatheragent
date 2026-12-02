# travel_agent/api/server.py
"""FastAPI 服务 — POST 提交任务 + GET SSE 流式 + 静态页面"""

import asyncio
import json
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from travel_agent.auth import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    create_token,
    get_user_id_from_request,
    hash_password,
    verify_password,
)
from travel_agent.schema.request import PlanForm

from .task_manager import get_task_manager

app = FastAPI(title="AI 旅行智能助手 API", version="3.0")

# 静态文件
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_static_dir = _PROJECT_ROOT / "static"
if _static_dir.is_dir():
    import os as _os
    app.mount("/static", StaticFiles(directory=_os.fspath(_static_dir)), name="static")


class PlanRequest(BaseModel):
    query: str


class AuthRequest(BaseModel):
    username: str
    password: str


def _start_session(request: Request, response: Response, user_id: str, username: str) -> dict:
    token = create_token(user_id)
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True,
        secure=request.url.scheme == "https", samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"user_id": user_id, "username": username, "token": token}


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
def register(req: AuthRequest, request: Request, response: Response):
    """注册新用户。"""
    if len(req.username) < 2 or len(req.password) < 4:
        raise HTTPException(400, "用户名至少2位，密码至少4位")
    from travel_agent.memory import MemoryManager
    mm = MemoryManager()
    user_id = mm.store.register_user(req.username, hash_password(req.password))
    if not user_id:
        raise HTTPException(409, "用户名已存在")
    return _start_session(request, response, user_id, req.username)


@app.post("/api/auth/login")
def login(req: AuthRequest, request: Request, response: Response):
    """用户登录。"""
    from travel_agent.memory import MemoryManager
    mm = MemoryManager()
    user = mm.store.authenticate_user(req.username)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "用户名或密码错误")
    return _start_session(request, response, user["user_id"], req.username)


@app.get("/api/auth/me")
def current_account(response: Response, user_id: str = Depends(get_user_id_from_request)):
    """Load the authenticated account for the browser."""
    from travel_agent.memory import MemoryManager

    username = MemoryManager().store.get_username(user_id)
    if username is None:
        raise HTTPException(401, "登录账号已不可用，请重新登录")
    response.headers["Cache-Control"] = "no-store"
    return {"user_id": user_id, "username": username}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    """Clear the browser's session cookie."""
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=request.url.scheme == "https", samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}


@app.post("/api/plan")
async def submit_plan(req: PlanForm | PlanRequest, user_id: str = Depends(get_user_id_from_request)):
    """提交旅行规划任务，立即返回 task_id。"""
    form = req if isinstance(req, PlanForm) else None
    query = form.describe() if form else req.query.strip()
    if not query:
        raise HTTPException(400, "查询内容不能为空")

    tm = get_task_manager()
    ctx = tm.create(query, user_id, form)

    # 异步启动规划任务（不阻塞响应）
    asyncio.create_task(_run_plan(ctx))

    return {"task_id": ctx.task_id, "status": ctx.status}


@app.get("/api/plan/{task_id}/stream")
async def stream_plan(task_id: str, user_id: str = Depends(get_user_id_from_request)):
    """SSE 流式端点 — 实时推送规划过程。"""
    tm = get_task_manager()
    ctx = tm.get(task_id)
    if ctx is None or ctx.user_id != user_id:
        raise HTTPException(404, "任务不存在")

    return EventSourceResponse(tm.stream_events(task_id), ping=5)


@app.get("/api/plan/{task_id}")
async def get_result(task_id: str, response: Response, user_id: str = Depends(get_user_id_from_request)):
    """查询任务结果。"""
    ctx = get_task_manager().get(task_id)
    if ctx is None or ctx.user_id != user_id:
        raise HTTPException(404, "任务不存在")
    response.headers["Cache-Control"] = "no-store"
    return {
        "task_id": task_id,
        "status": ctx.status,
        "result": ctx.result,
        "error": ctx.error,
    }


async def _run_plan(ctx):
    """后台执行旅行规划任务。"""
    ctx.status = "running"
    mcp = None

    try:
        from travel_agent.llm.client import get_client
        from travel_agent.mcp_clients.manager import MCPClientManager
        from travel_agent.agents.planner import PlannerAgent

        ctx.emit("log", message="正在初始化 LLM 和 MCP 服务...")

        llm = get_client()
        mcp = MCPClientManager()

        ctx.emit("log", message="正在连接外部服务...")
        connected = await mcp.connect_all()
        ctx.emit("log", message=f"MCP 已连接: {list(connected.keys())}")

        def _on_stream_chunk(chunk: str):
            ctx.emit("stream", message=chunk)

        planner = PlannerAgent(llm_client=llm, mcp_manager=mcp)
        result = await planner.run(ctx.query, {
            "form": ctx.form,
            "user_id": ctx.user_id,
            "stream_callback": _on_stream_chunk,
            "progress_callback": ctx.log,
        })

        if result.success:
            # === 偏好记忆保存 ===
            try:
                if ctx.user_id != "anonymous":
                    from travel_agent.memory import MemoryManager
                    mm = MemoryManager()
                    final_answer = result.data.get("final_answer", "")
                    # 1. 从备注提取显式偏好 (importance=5)
                    pref_keywords = ["喜欢", "偏好", "不要太", "不想", "希望", "带孩子", "老人",
                                     "不要", "不喜欢", "讨厌", "避免", "拒绝", "别", "勿"]
                    notes = (ctx.form.notes if ctx.form else ctx.query).split("，")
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
                                resp = await asyncio.to_thread(call_llm_json, [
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
                            resp = await asyncio.to_thread(call_llm_json, [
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
                "agent_status": data.get("agent_status", {}),
                "evaluation": data.get("evaluation", {}),
                "elapsed": result.metadata.get("elapsed_seconds", 0),
            }
            ctx.status = "done"
            ctx.emit("done", data={"result": ctx.result})
        else:
            ctx.error = result.error or "未知错误"
            ctx.status = "error"
            ctx.emit("error", data={"message": ctx.error})

    except Exception as e:
        ctx.status = "error"
        ctx.error = str(e)
        ctx.emit("error", data={"message": str(e)})
    finally:
        if mcp is not None:
            try:
                await mcp.cleanup()
            except Exception:
                pass


def _safe_dict(obj) -> dict:
    """复制节点输出并限制文本字段的长度。"""
    if not isinstance(obj, dict):
        return {}
    clean = {}
    for key, value in obj.items():
        if isinstance(value, dict):
            clean[key] = _safe_dict(value)
        elif isinstance(value, str) and len(value) > 5000:
            clean[key] = value[:5000] + "..."
        else:
            clean[key] = value
    return clean


def start_server(host: str = "0.0.0.0", port: int = 8502):
    """用 uvicorn.run 启动 FastAPI 服务。"""
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="info")
