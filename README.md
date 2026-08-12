# AI 旅行智能助手

基于 Multi-Agent + MCP 架构的国内旅行规划系统。输入目的地和日期，自动查询天气、景点、酒店，生成逐日行程。

**技术栈**: Python 3.10+ / FastAPI + SSE / Qwen-Plus / MCP / SQLite (可选 PostgreSQL)

---

## 快速开始

```bash
pip install -r travel_agent/requirements.txt
cp .env.example .env  # 填入 API Key
python app.py         # http://localhost:8502
```

| 服务 | 用途 | 获取 |
|------|------|------|
| DashScope | LLM 对话（必填） | dashscope.console.aliyun.com |
| 高德地图 | 天气/景点/路线（必填） | console.amap.com |
| SerpAPI | 酒店搜索（可选） | serpapi.com |

---

## 架构

```
用户 → index.html
        ↓ POST /api/plan → SSE 流式推送 + 轮询兜底
      PlannerAgent（全链路）
        ├─ 意图分析（LLM JSON + 偏好记忆加载）
        ├─ Phase 1: 3 Agent 并行 (Semaphore(7), 共享 state)
        │   ├─ WeatherAgent（高德天气 → LLM 降级）
        │   ├─ HotelAgent（SerpAPI → LLM 降级）
        │   └─ AttractionAgent（高德 POI）
        ├─ Phase 2: 行程生成（概况规划→逐天串行→距离校验）
        └─ Phase 3: 最终回答（SSE 逐字流式）
        → 偏好记忆保存（备注提取 + LLM 补充 + 冲突检测）
```

### 4 个 Agent

| Agent | 功能 | 数据源 |
|-------|------|--------|
| PlannerAgent | 全链路编排：意图分析→并行查询→逐天行程→流式回答 | LLM + 高德 |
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
| weather_current | WeatherAgent | 高德 |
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
| 流式输出 | 行程逐天推送 + 最终回答逐字 SSE |
| 概况规划 | LLM 先分配每日主题+节奏，再逐天展开 |
| 共享 state | 子 Agent 同享 {destination, dates, interests, ...} |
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
    ├── auth/auth.py          # JWT + bcrypt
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
