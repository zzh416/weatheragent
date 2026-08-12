# AI 旅行智能助手 — 项目结构文档

## 项目概述

基于 Multi-Agent + MCP 架构的国内旅行规划系统。输入目的地和日期，自动查询天气、景点、酒店，生成逐日行程。

**技术栈**: Python 3.10+ / FastAPI + SSE / Qwen-Plus / MCP / SQLite (可选 PostgreSQL)

---

## 目录树

```
weatheragent/
├── app.py                              # 启动入口 (uvicorn)
├── README.md / PROJECT_STRUCTURE.md
├── .env / .env.example / .gitignore
├── .claude/skills/                     # 10 个 Skill 目录（7 个运行时 + 3 个 Claude Code）
├── static/
│   ├── index.html                      # 单页应用（登录/省市级联/SSE流式）
│   └── locations.json                  # 34 省 495 市
└── travel_agent/
    ├── config.py                       # 全局配置 + API Key + DATABASE_URL
    ├── requirements.txt
    ├── api/
    │   ├── server.py                   # FastAPI（auth + plan + SSE + 记忆保存）
    │   └── task_manager.py             # 异步任务 + SSE 事件队列
    ├── auth/auth.py                    # JWT + bcrypt
    ├── agents/                         # 4 个 Agent + 基类
    │   ├── __init__.py                 #   导出
    │   ├── base.py                     #   Agent 基类 + AgentResult
    │   ├── planner.py                  #   规划器（意图分析→并行查询→行程生成→回答）
    │   ├── weather_agent.py            #   天气（高德）
    │   ├── hotel_agent.py              #   酒店（SerpAPI → LLM）
    │   └── attraction_agent.py         #   景点（高德 POI）
    ├── skills/loader.py                # SkillLoader（5级加载+exec注入+缓存）
    ├── llm/client.py                   # LLM 客户端（Semaphore(7)+流式）
    ├── mcp_clients/
    │   ├── manager.py                  # MCPClientManager
    │   └── config.py                   # 2 Server 配置 + AGENT_MCP_MAP
    ├── mcp_servers/hotel_server.py     # SerpAPI 酒店
    ├── schema/                         # Pydantic 响应模型
    │   ├── __init__.py
    │   └── response.py
    ├── memory/
    │   ├── __init__.py                 # MemoryManager
    │   ├── profile_store.py            # PG/SQLite + 用户认证
    │   └── session_cache.py            # Redis/内存降级缓存
    └── utils/logger.py                 # AgentLogger
```

---

## 模块详解

### 1. API 层 (`api/`)

| 文件 | 功能 |
|------|------|
| `server.py` | 5 端点：auth/register, auth/login, plan(POST), plan/stream(SSE), plan/{id}(GET)。后台任务执行规划 + 偏好记忆保存（备注提取+LLM补充+冲突检测） |
| `task_manager.py` | TaskContext（asyncio.Queue SSE）+ TaskManager（创建/查询/10s心跳） |

### 2. Agent 系统 (`agents/`)

| 文件 | 功能 | 闪光点 |
|------|------|--------|
| `base.py` | Agent 基类 + AgentResult | execute_skill 统一接口 |
| `planner.py` | 全链路：意图分析(LLM JSON) → 3 Agent 并行查询(天气/酒店/景点) → 逐天行程生成 → 最终回答 | 加载偏好记忆；共享 state；距离校验警告注入；流式输出 |
| `weather_agent.py` | LLM tool-calling 选 skill → 并行调 weather_current + forecast | 高德天气 |
| `hotel_agent.py` | 酒店搜索 + 条件筛选 | MCP → LLM 降级 |
| `attraction_agent.py` | 景点 POI 搜索 | 高德 POI |

**Phase 1 共享 state**：所有子 Agent 拿到相同的 `{destination, dates, interests, area_preference, budget_per_night}`，消除信息孤岛。

**距离校验**：生成完后提取所有 location 字段 → 高德 geocode API 批量坐标转换 → 距离矩阵 API 计算所有点对距离 → distance>90分钟注入警告。

### 3. Skill 系统

**引擎**: `skills/loader.py` — 从 `.claude/skills/` 读取 7 个运行时 Skill。注入函数：`try_mcp_or_llm`（MCP优先+2s超时+LLM降级+3层缓存）、`async_llm_json`、`logger`。

| Skill | 调用者 | API |
|-------|--------|-----|
| weather_current | WeatherAgent | 高德 |
| weather_forecast | WeatherAgent | 高德 |
| poi_search | AttractionAgent | 高德 |
| hotel_search | HotelAgent | SerpAPI |
| hotel_filter | HotelAgent | SerpAPI/本地 |
| knowledge_query | PlannerAgent | LLM |
| itinerary_generate | PlannerAgent | LLM |

### 4. 认证 (`auth/`)

`hash_password` (SHA-256+salt)、`verify_password`、`create_token` (JWT 72h)、`verify_token`、`get_user_id_from_request`。

### 5. LLM 客户端 (`llm/`)

| 函数 | 功能 |
|------|------|
| `call_llm` | 文本生成（支持 stream=True） |
| `call_llm_stream` | 流式生成器 |
| `call_llm_with_tools` | Function Calling |
| `call_llm_json` | JSON 模式 |

`threading.Semaphore(7)` 限流，3 个调用函数均受控。

### 6. MCP (`mcp_clients/` + `mcp_servers/`)

2 Server：amap (uvx, 天气/POI/路线), hotel (python, SerpAPI)。

| 文件 | 功能 |
|------|------|
| `manager.py` | connect_all / call_tool / cleanup |
| `config.py` | 配置 + 前置检查 + AGENT_MCP_MAP |

### 7. 记忆系统 (`memory/`)

| 文件 | 功能 |
|------|------|
| `__init__.py` | MemoryManager：偏好记忆 CRUD |
| `profile_store.py` | PG/SQLite 双模：users + user_memories |
| `session_cache.py` | Redis/内存自动降级缓存 |

**偏好记忆保存**：备注关键词直接存(importance=5) → LLM 提取隐性偏好(importance=3) → 冲突检测(新旧矛盾时 LLM 判断并删除旧记录)。

---

## 整体评估

### 闪光点

1. **Planner-MultiAgent 架构** — 意图分析 → 共享state并行 → 概况+逐天行程+距离校验 → 流式回答
2. **Skill 系统** — 5级渐进加载 + `try_mcp_or_llm` 三级容错 + 3层缓存
3. **偏好记忆** — 备注显式+LLM隐式+冲突检测自动删除旧偏好
4. **性能优化** — Semaphore(7) / 三层缓存 / 流式输出 / 超时保底 / 轮询兜底
5. **Python 计算 + LLM 描述** — 日期/区域/距离校验由代码完成，LLM 只写活动
6. **数据库双模** — PG/SQLite 自动降级，缓存 Redis/内存自动降级
7. **共享 state** — 消除 Agent 间信息孤岛

### 待改进

1. **搜索效率** — `search_memory` 用 LIKE，PG 下可改全文搜索
2. **LLM 并发** — Semaphore 值静态，可加动态调整或限流检测
3. **前端交互** — 可增加偏好管理 UI、历史规划浏览
