# AI 旅行智能助手

基于 Multi-Agent + MCP 架构的国内旅行规划系统。输入目的地和日期，自动查询天气、景点、酒店，生成逐日行程。

**技术栈**: Python 3.10+ / FastAPI + SSE / LangGraph / Qwen-Plus / MCP / SQLite (可选 PostgreSQL)

---

## 快速开始

```bash
pip install -r travel_agent/requirements.txt
cp .env.example .env  # 填入 API Key
python app.py         # http://localhost:8502
```

打开页面后，先登录或注册账号，再填写旅行表单。规划进度和结果只对提交任务的账号开放。

| 服务 | 用途 | 获取 |
|------|------|------|
| DashScope | LLM 对话（必填） | dashscope.console.aliyun.com |
| 高德地图 | 天气/景点/路线（必填） | console.amap.com |
| SerpAPI | 酒店搜索（可选） | serpapi.com |

---

## 架构

```
旅行表单 → POST /api/plan → LangGraph 工作流
   准备表单数据和备注偏好
         ↓
   并行查询天气、酒店、景点和攻略建议
         ↓ 分支各自写入任务状态和数据来源
   汇合结果 → 生成行程 → 流式输出攻略
            SSE 进度与结果 + 轮询兜底
```

表单可直接提交 `destination`、`origin`、`start_date`、`end_date`、`budget`、`travelers` 和 `notes`。日期使用 `YYYY-MM-DD`，也可留待确定。后端按往返日期计算天数，旧的 `{"query": "…"}` 请求仍可使用。

天气按旅行日期匹配高德预报。缺失日期显示「暂无已核实预报」，酒店和景点查询照常执行。任务结果中的 `agent_status` 提供查询状态和来源。

### 4 个 Agent

| Agent | 功能 | 数据源 |
|-------|------|--------|
| PlannerAgent | LangGraph 编排、备注解析、逐天行程和流式回答 | LLM + 高德 |
| WeatherAgent | 天气查询 | 高德 maps_weather |
| HotelAgent | 酒店搜索 + 条件筛选 | SerpAPI |
| AttractionAgent | 景点 POI 搜索 | 高德 text_search |

### 2 个 MCP Server

| Server | 工具 |
|--------|------|
| amap | maps_weather, maps_text_search, maps_around_search, route |
| hotel | search_hotels, filter_hotels |

### 7 个运行时 Skill (.claude/skills/)

| Skill | 调用者 | API |
|-------|--------|-----|
| weather_current | 可选的实时天气 Skill | 高德 |
| weather_forecast | WeatherAgent | 高德 |
| poi_search | AttractionAgent | 高德 |
| hotel_search | HotelAgent | SerpAPI |
| hotel_filter | HotelAgent | SerpAPI/本地 |
| knowledge_query | PlannerAgent | LLM |
| itinerary_generate | PlannerAgent | LLM |

### 性能优化

| 优化 | 说明 |
|------|------|
| Semaphore(7) | 7 路 LLM 全并发 |
| 三层缓存 | hotel 6h / POI 30min / LLM 1h，Redis/内存降级 |
| 流式输出 | 按任务推送逐天进度和攻略文字 |
| 概况规划 | LLM 先分配每日主题+节奏，再逐天展开 |
| 共享状态 | 各节点读取所需表单字段，分别提交各自的查询结果 |
| 距离校验 | 高德 geocode + distance API，>90min 警告 |
| 超时保底 | asyncio.wait_for(60s)，MCP 2s 快速失败 |
| 轮询兜底 | SSE 断开自动切 2s 轮询 |

### 记忆系统

| 存储 | 用途 |
|------|------|
| `user_memories` 表 | 备注提取(importance=5) + LLM 补充(importance=3) |
| `session_cache` | 技能结果缓存（hotel 6h / POI 30min），Redis/内存降级 |
| 冲突检测 | 新旧偏好矛盾时 LLM 自动删除旧记录 |

---

## 项目结构

```
weatheragent/
├── app.py                    # 启动入口
├── static/index.html         # 前端（登录+省市级联+SSE）
├── .claude/skills/           # 10 个 Skill（7 运行时 + 3 Claude Code）
└── travel_agent/
    ├── api/server.py         # FastAPI（auth + plan + SSE + 记忆保存）
    ├── api/task_manager.py   # 异步任务 + SSE 队列
    ├── auth/auth.py          # JWT + scrypt
    ├── agents/               # 4 Agent（Planner+Weather+Hotel+Attraction）
    ├── skills/loader.py      # SkillLoader（5级加载+注入+缓存）
    ├── llm/client.py         # LLM 客户端（Semaphore(7)+流式）
    ├── mcp_clients/          # MCP 管理（2 Server）
    ├── mcp_servers/          # hotel_server.py
    ├── memory/               # 记忆系统（profile+cache）
    └── utils/logger.py       # 结构化日志
```

---

## 常见问题

**端口占用** → `python app.py --port 8080`
**天气不可用** → AMAP_API_KEY 未配置
**酒店搜不到** → SERPAPI_API_KEY 未配置，自动 LLM 降级
