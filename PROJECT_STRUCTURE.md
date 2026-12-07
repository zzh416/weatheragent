# AI 旅行智能助手 — 项目结构文档

## 项目概述

基于 Multi-Agent + MCP 架构的国内旅行规划系统。输入目的地和日期，自动查询天气、景点、酒店，生成逐日行程。

**技术栈**：Python 3.10+、FastAPI + SSE、Qwen-Plus、MCP、PostgreSQL

---

## 目录树

```
weatheragent/
├── app.py                              # 启动入口 (uvicorn)
├── README.md / PROJECT_STRUCTURE.md
├── .env / .env.example / .gitignore
├── .claude/skills/                     # 10 个 Skill 目录（6 个参与规划匹配）
├── static/
│   ├── index.html                      # 单页应用（登录/省市级联/SSE流式）
│   └── locations.json                  # 34 省 495 市
└── travel_agent/
    ├── config.py                       # 全局配置 + API Key + DATABASE_URL
    ├── requirements.txt
    ├── api/
    │   ├── server.py                   # FastAPI（auth + plan + SSE + 记忆保存）
    │   └── task_manager.py             # 异步任务 + SSE 事件队列
    ├── auth/auth.py                    # JWT + scrypt
    ├── agents/                         # 4 个 Agent + 基类
    │   ├── __init__.py                 #   导出
    │   ├── base.py                     #   Agent 基类 + AgentResult
    │   ├── planner.py                  #   规划器（意图分析→并行查询→行程生成→回答）
    │   ├── weather_agent.py            #   天气预报（Open-Meteo）
    │   ├── hotel_agent.py              #   酒店（SerpAPI → LLM）
    │   └── attraction_agent.py         #   景点（高德 POI）
    ├── skills/loader.py                # SkillLoader（5级加载+exec注入+缓存）
    ├── llm/client.py                   # LLM 客户端（Semaphore(7)+流式）
    ├── mcp_clients/
    │   ├── manager.py                  # MCPClientManager
    │   └── config.py                   # 3 Server 配置和前置检查
    ├── mcp_servers/
    │   ├── hotel_server.py             # SerpAPI 酒店
    │   └── weather_server.py           # Open-Meteo 天气预报
    ├── schema/                         # Pydantic 响应模型
    │   ├── __init__.py
    │   └── response.py
    ├── memory/
    │   ├── __init__.py                 # MemoryManager
    │   ├── profile_store.py            # PostgreSQL 用户账号和偏好
    │   └── session_cache.py            # PostgreSQL 查询结果缓存
    └── utils/logger.py                 # AgentLogger
```

---

## 模块详解

### 1. API 层 (`api/`)

| 文件 | 功能 |
|------|------|
| `server.py` | 登录、计划提交、SSE、轮询和偏好确认。计划完成时记录偏好冲突证据，结果可附更新建议 |
| `task_manager.py` | TaskContext（asyncio.Queue SSE）+ TaskManager（创建/查询/10s心跳） |

### 2. Agent 系统 (`agents/`)

| 文件 | 功能 | 闪光点 |
|------|------|--------|
| `base.py` | Agent 基类 + AgentResult | 根据任务和所需结果选择技能，记录执行来源 |
| `planner.py` | 全链路：意图分析(LLM JSON) → 3 Agent 并行查询(天气/酒店/景点) → 逐天行程生成 → 最终回答 | 加载偏好记忆；共享 state；距离校验警告注入；流式输出 |
| `weather_agent.py` | 查询天气预报并按日期匹配到行程 | Open-Meteo 十日预报 |
| `hotel_agent.py` | 酒店搜索 + 条件筛选 | MCP → LLM 降级 |
| `attraction_agent.py` | 景点 POI 搜索 | 高德 POI |

**Phase 1 共享 state**：所有子 Agent 拿到相同的 `{destination, dates, interests, area_preference, budget_per_night}`，消除信息孤岛。

**距离校验**：生成完后提取所有 location 字段 → 高德 geocode API 批量坐标转换 → 距离矩阵 API 计算所有点对距离 → distance>90分钟注入警告。

### 3. Skill 系统

首次处理技能请求时，`skills/loader.py` 从 `.claude/skills/` 读取运行时清单元数据。Agent 提供任务、调用参数和所需结果键，加载器用 `runtime.result_key`、参数定义、任务关键词、MCP 连接状态和优先级匹配候选。候选并列时可由模型选择。执行时按需读取选中技能的正文、参考资料和脚本，模型调用通过 `async_llm_json` 将正文和参考资料加入系统提示词。执行环境还提供 `try_mcp_or_llm` 和 `logger`。成功的酒店、天气和景点 MCP 查询结果共享 PostgreSQL 的 `session_cache` 表。

| Agent | 所需结果键 | 内置技能 | 数据源 |
|-------|------------|----------|--------|
| WeatherAgent | `forecasts` | `weather_forecast` | Open-Meteo |
| AttractionAgent | `pois` | `poi_search` | 高德 |
| HotelAgent | `hotels` | `hotel_search` | SerpAPI |
| HotelAgent | `filtered` | `hotel_filter` | SerpAPI/本地 |
| PlannerAgent | `summary` | `knowledge_query` | LLM |
| PlannerAgent | `days` | `itinerary_generate` | LLM |

已有的 `runtime.capability` 清单仍可按标准结果键匹配，例如 `poi.search` 对应 `pois`。各结果的调用参数见 [README](README.md#skill-发现与选择) 和内置技能的 `tool_definition.parameters`。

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

应用连接 3 个 MCP Server，其中 `amap` 查地点和路线，`hotel` 通过 SerpAPI 查酒店，`weather` 通过 Open-Meteo 查询十日预报。

| 文件 | 功能 |
|------|------|
| `manager.py` | connect_all / call_tool / cleanup |
| `config.py` | Server 配置和前置检查 |

### 7. 记忆系统 (`memory/`)

| 文件 | 功能 |
|------|------|
| `__init__.py` | MemoryManager：偏好记忆 CRUD |
| `profile_store.py` | PostgreSQL 账号、长期偏好、冲突证据和确认状态 |
| `preferences.py` | 从用户原话判断偏好是否与已有记忆冲突，并识别同义候选 |
| `session_cache.py` | PostgreSQL 技能结果缓存 |

当前行程优先采用本次需求。90 天内三次独立行程提出同一个冲突偏好时，页面提供更新选择。确认只替换对应的偏好条目，旧记忆中的其他条款保留。

---

## 整体评估

### 闪光点

1. **Planner-MultiAgent 架构** — 意图分析 → 共享state并行 → 概况+逐天行程+距离校验 → 流式回答
2. **Skill 系统** — 5级渐进加载、`try_mcp_or_llm` 容错和查询缓存
3. **偏好记忆** — 识别重复出现的冲突偏好，经确认后更新对应记忆
4. **性能优化** — Semaphore(7)、查询缓存、流式输出、超时保底和轮询兜底
5. **Python 计算 + LLM 描述** — 日期/区域/距离校验由代码完成，LLM 只写活动
6. **数据库** — PostgreSQL 保存账号、偏好和查询缓存
7. **共享 state** — 消除 Agent 间信息孤岛

### 待改进

1. **搜索效率** — `search_memory` 用 LIKE，PG 下可改全文搜索
2. **LLM 并发** — Semaphore 值静态，可加动态调整或限流检测
3. **前端交互** — 可增加偏好管理 UI、历史规划浏览
