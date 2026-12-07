# travel_agent/api/server.py
"""FastAPI 服务 — POST 提交任务 + GET SSE 流式 + 静态页面"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import date
from hashlib import sha256
from pathlib import Path
from unicodedata import normalize

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.exc import SQLAlchemyError
from sse_starlette.sse import EventSourceResponse

from travel_agent.auth import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    create_token,
    get_user_id_from_request,
    hash_password,
    verify_password,
)
from travel_agent.memory.preferences import preference_identity, review_preferences
from travel_agent.schema.request import PlanForm
from travel_agent.utils.file_logging import configure_file_logging, task_log_id

from .task_manager import get_task_manager

logger = logging.getLogger(__name__)


def _initialize_storage() -> None:
    from travel_agent.memory import ProfileStore, get_session_cache

    storage_logger = logging.getLogger("travel_agent.memory.startup")
    try:
        ProfileStore()
        get_session_cache()
    except (SQLAlchemyError, ValueError):
        storage_logger.error("PostgreSQL 初始化失败", extra={"event": "storage_init_failed"})
        raise RuntimeError("PostgreSQL 初始化失败，请检查 DATABASE_URL、数据库服务和建表权限。") from None
    storage_logger.info("PostgreSQL 初始化完成", extra={"event": "storage_ready"})


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_file_logging()
    await asyncio.to_thread(_initialize_storage)
    logger.info("应用启动完成", extra={"event": "service_started"})
    try:
        yield
    finally:
        logger.info("应用关闭", extra={"event": "service_stopped"})


app = FastAPI(title="AI 旅行智能助手 API", version="3.0", lifespan=lifespan)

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


class PreferenceDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suggestion_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    save: StrictBool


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


@app.post("/api/plan/{task_id}/preference")
def decide_preference(task_id: str, decision: PreferenceDecision, user_id: str = Depends(get_user_id_from_request)):
    """保存或拒绝属于当前账号的行程偏好建议。"""
    from travel_agent.memory import ProfileStore

    ctx = get_task_manager().get(task_id)
    if ctx is None or ctx.user_id != user_id:
        raise HTTPException(404, "任务不存在")
    suggestions = (ctx.result or {}).get("preference_suggestions", ())
    if ctx.status != "done" or not any(item["id"] == decision.suggestion_id for item in suggestions):
        raise HTTPException(409, "这份行程没有可确认的偏好建议")
    try:
        resolved = ProfileStore().resolve_preference_change(user_id, task_id, decision.suggestion_id, decision.save)
    except (SQLAlchemyError, ValueError):
        raise HTTPException(503, "暂时无法保存偏好决定，请稍后重试") from None
    if not resolved:
        raise HTTPException(409, "这条偏好建议已过期或已处理")
    return {"saved": decision.save}


def _preference_trip_key(intent: dict) -> str:
    destination = intent.get("destination")
    if not isinstance(destination, str):
        return ""
    city = "".join(normalize("NFKC", destination).casefold().split()).removesuffix("市")
    if not city:
        return ""
    dates = intent.get("dates")
    start = intent.get("check_in") or (dates.partition("~")[0].strip() if isinstance(dates, str) else "")
    try:
        start = date.fromisoformat(start).isoformat()
    except (TypeError, ValueError):
        start = ""
    # 修改备注、酒店或返程日期的重新规划属于同一行程。
    return sha256(f"{city}\n{start}".encode("utf-8")).hexdigest()


async def _record_plan_preferences(ctx, intent: dict) -> list[dict]:
    from travel_agent.memory import ProfileStore

    request = (ctx.form.notes if ctx.form else ctx.query).strip()
    if not request or ctx.user_id == "anonymous":
        return []
    trip_key = _preference_trip_key(ctx.form.to_intent() if ctx.form else intent)
    store = await asyncio.to_thread(ProfileStore)
    memories = await asyncio.to_thread(store.search_memory, ctx.user_id, memory_type="preference")
    candidates = await asyncio.to_thread(store.recent_preference_candidates, ctx.user_id)
    changes = await asyncio.wait_for(
        asyncio.to_thread(review_preferences, request[:4000], memories, candidates), timeout=10,
    )

    suggestions = []
    for change in changes:
        if change.memory_key:
            if trip_key:
                suggestion = await asyncio.to_thread(
                    store.record_preference_change, ctx.user_id, ctx.task_id, trip_key, change,
                    requested_at=ctx.requested_at,
                )
                if suggestion:
                    suggestions.append(suggestion)
        else:
            key = "pref_" + sha256(preference_identity(change.value).encode("utf-8")).hexdigest()
            await asyncio.to_thread(store.save_memory, ctx.user_id, key, change.value, "preference", 5)
    return suggestions


async def _run_plan(ctx):
    """后台执行旅行规划任务。"""
    ctx.status = "running"
    mcp = None
    log_token = task_log_id.set(ctx.task_id)
    logger.info("开始生成行程", extra={"event": "plan_started"})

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
            data = result.data or {}
            suggestions = []
            try:
                suggestions = await _record_plan_preferences(ctx, _safe_dict(data.get("intent")))
            except Exception:
                logger.warning("旅行偏好暂时无法记录")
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
            if suggestions:
                ctx.result["preference_suggestions"] = suggestions
            ctx.status = "done"
            logger.info("行程生成完成", extra={"event": "plan_completed", "elapsed": ctx.result["elapsed"]})
            ctx.emit("done", data={"result": ctx.result})
        else:
            ctx.error = result.error or "未知错误"
            ctx.status = "error"
            logger.error("行程生成失败", extra={"event": "plan_failed"})
            ctx.emit("error", data={"message": ctx.error})

    except Exception as e:
        ctx.status = "error"
        ctx.error = str(e)
        logger.exception("行程任务异常", extra={"event": "plan_failed"})
        ctx.emit("error", data={"message": str(e)})
    finally:
        try:
            if mcp is not None:
                await mcp.cleanup()
        except Exception:
            logger.warning("清理 MCP 连接失败", extra={"event": "mcp_cleanup_failed"})
        finally:
            task_log_id.reset(log_token)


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
