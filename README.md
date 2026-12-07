# AI 旅行智能助手

基于 Multi-Agent + MCP 架构的国内旅行规划系统。输入目的地和日期，自动查询天气、景点、酒店，生成逐日行程。

**技术栈**：Python 3.10+、FastAPI + SSE、LangGraph、Qwen-Plus、MCP、PostgreSQL

---

## 快速开始

账号、旅行偏好和查询缓存使用 PostgreSQL。将 `.env.example` 复制为 `.env` 并填写需要的 API 密钥。Windows 本地开发建议运行以下命令。

```powershell
.\start.ps1
```

`start.ps1` 使用已配置的 `DATABASE_URL`。未配置时，需要先打开 Docker Desktop，脚本将启动 Compose 中的 PostgreSQL。也可以运行 `docker compose up -d --build` 启动完整服务。[配置、启动和旧数据迁移](STARTUP.md)

打开[旅行规划页面](http://127.0.0.1:8502/)后，先登录或注册账号，再填写旅行表单。规划进度和结果只对提交任务的账号开放。

| 服务 | 用途 | 获取 |
|------|------|------|
| DashScope | LLM 对话（必填） | dashscope.console.aliyun.com |
| 高德地图 | 景点、路线和酒店行政区核实（必填） | console.amap.com |
| Open-Meteo | 行程天气预报，非商用接口无需密钥 | [Open-Meteo API 文档](https://open-meteo.com/en/docs) |
| SerpAPI | 酒店搜索（可选） | serpapi.com |

---

## 架构

```
旅行表单 → POST /api/plan → LangGraph 工作流
   准备表单数据和备注偏好
         ↓
   并行查询天气、酒店、景点和攻略建议
         ↓ 分支各自写入任务状态和数据来源
   汇合结果 → 批量生成逐日行程 → 校验并输出攻略
            SSE 进度与结果 + 轮询兜底
```

表单可直接提交 `destination`、`origin`、`start_date`、`end_date`、`budget`、`travelers` 和 `notes`。日期使用 `YYYY-MM-DD`，也可留待确定。后端按往返日期计算天数，旧的 `{"query": "…"}` 请求仍可使用。

结果展示目的地当地当天起 10 天的逐日天气与最高、最低气温。逐日行程按日期匹配预报，缺少预报的日期显示「暂无已核实预报」。地名优先通过 Open-Meteo 解析，已配置高德时可为部分国内地名补充定位。 [Open-Meteo 预报文档](https://open-meteo.com/en/docs)

进度日志展示选中的 Skill 和数据来源。结果顶部显示酒店报价数量或模型降级原因，任务结果中的 `agent_status` 提供查询状态和来源。

住宿区域可由行程自动匹配。系统先查询目的地和预算内的酒店，再用每天首末可定位的行程地点对候选排序，展示推荐住宿位置和平均直线距离。多日行程用同一家已核实的推荐酒店安排首日入住、中间日续住和末日退房。本次请求明确指定住宿区县时，HotelAgent 会用高德核实候选是否在该区内。房型作为规划要求，报价来自 SerpAPI。

### 4 个 Agent

| Agent | 功能 | 数据源 |
|-------|------|--------|
| PlannerAgent | LangGraph 编排、备注解析、逐天行程和流式回答 | LLM + 高德 |
| WeatherAgent | 十日预报与行程日期天气 | Open-Meteo |
| HotelAgent | 酒店搜索 + 条件筛选 | SerpAPI |
| AttractionAgent | 景点 POI 搜索 | 高德 text_search |

### 3 个 MCP Server

| Server | 工具 |
|--------|------|
| amap | maps_weather, maps_text_search, maps_around_search, route |
| weather | get_weather_forecast |
| hotel | search_hotels, filter_hotels |

### Skill 发现与选择

Agent 根据当前任务需要的结果查找技能。例如景点 Agent 需要 `pois`，把目的地、兴趣和任务交给技能目录匹配。首次查找时读取 `.claude/skills/` 下的清单元数据。目录核对所需结果、参数定义和 MCP 可用性，再根据任务关键词和优先级排序。候选并列时可由模型在候选 ID 中选择。脚本在选中后按需读取、编译和执行。规划结果的 `agent_status` 记录实际执行的技能和数据来源。

选定技能后，加载器依次读取 `SKILL.md` 正文、`references/` 下的 Markdown 资料和脚本源码，然后检查入口、编译并执行。入口无效时尝试下一个候选。正文和参考资料通过 `context["skill_instruction"]` 和 `context["skill_reference"]` 提供给脚本。脚本通过 `async_llm_json` 调用模型时，加载器把这些内容加入系统提示词。`try_mcp_or_llm` 的模型降级也使用这条路径。

要新增技能，在 `.claude/skills/` 下添加包含 `SKILL.md` 和可执行脚本的目录，声明 `runtime.result_key`、`tool_definition.parameters` 和 `mcp_dependencies`。脚本提供 `execute(arguments, context)`，成功时返回包含所声明结果键的字典。相同结果的技能共享调用参数，完整参数定义见对应的内置清单。可使用 `runtime.keywords` 和 `runtime.priority` 表达适用场景和优先级。重启服务后，在相应任务中即可发现新技能。已有清单中的六种标准 `runtime.capability` 值仍可使用。

| 任务 | 结果键 | 主要调用参数 | 内置技能 |
|------|--------|--------------|----------|
| 景点查询 | `pois` | `city`、`keywords`、`types` | `poi_search` |
| 酒店查询 | `hotels` | `destination`、`check_in`、`check_out`、`adults`、`area_preference` | `hotel_search` |
| 酒店筛选 | `filtered` | `hotels_data`、`max_price`、`location_keyword` | `hotel_filter` |
| 多日天气预报 | `forecasts` | `city` | `weather_forecast` |
| 攻略和出行建议 | `summary` | `topic`、`extra_context` | `knowledge_query` |
| 行程生成和补全 | `days` | `destination`、`dates`、`trip_days`、`single_day` | `itinerary_generate` |

### 性能优化

| 优化 | 说明 |
|------|------|
| Semaphore(7) | 7 路 LLM 全并发 |
| 查询缓存 | 成功的 MCP 查询结果写入 PostgreSQL 的 `session_cache` 表。酒店缓存 6 小时，天气和景点缓存 30 分钟。命中时保留来源和原始查询时间 |
| 流式输出 | 按任务推送生成进度和攻略段落 |
| 批量规划 | 日期明确时，最多 7 天一次生成。补齐缺失或冲突的日期后，由后端根据行程数据生成攻略 |
| 共享状态 | 各节点读取所需表单字段，分别提交各自的查询结果 |
| 距离校验 | 高德 geocode + distance API，>90min 警告 |
| 超时保底 | asyncio.wait_for(60s)，MCP 2s 快速失败 |
| 轮询兜底 | SSE 断开自动切 2s 轮询 |

### 记忆系统

| 存储 | 用途 |
|------|------|
| `users` 表 | 账号与密码哈希 |
| `user_memories` 表 | 已保存的长期旅行偏好 |
| `user_preference_observations` 表 | 近 90 天独立行程中的偏好冲突证据和确认状态 |
| `session_cache` | PostgreSQL 技能结果缓存 |

当前行程优先使用这次提出的要求。系统从用户原话识别与旧记忆冲突的新偏好，并按目的地和出发日期去重。90 天内，相同的新偏好在 3 次独立行程中与同一条旧偏好发生冲突，结果页会展示新旧内容并询问是否更新。带有本次限定、同行者要求或临时原因的请求用于当前行程。明确表达的新长期偏好在没有冲突时可作为初始记忆。

同一行程明确改选另一项偏好时，以最新提交为准。改回已保存的偏好会撤回该行程的冲突证据。证据降到门槛以下时，待确认建议会失效。选择「仅本次使用」后，该冲突需要重新累计不同的行程。行程结果通过可选的 `preference_suggestions` 数组提供建议。页面通过 `POST /api/plan/{task_id}/preference` 提交 `suggestion_id` 和 `save`。每条建议只影响对应的旧偏好。

---

## 项目结构

```
weatheragent/
├── app.py                    # 启动入口
├── static/index.html         # 前端（登录+省市级联+SSE）
├── .claude/skills/           # 旅行 Skill 和 Claude Code 开发 Skill
└── travel_agent/
    ├── api/server.py         # FastAPI（auth + plan + SSE + 记忆保存）
    ├── api/task_manager.py   # 异步任务 + SSE 队列
    ├── auth/auth.py          # JWT + scrypt
    ├── agents/               # 4 Agent（Planner+Weather+Hotel+Attraction）
    ├── skills/loader.py      # SkillLoader（5级加载+注入+缓存）
    ├── llm/client.py         # LLM 客户端（Semaphore(7)+流式）
    ├── mcp_clients/          # MCP 管理（3 Server）
    ├── mcp_servers/          # weather_server.py、hotel_server.py
    ├── memory/               # 记忆系统（profile+cache）
    └── utils/logger.py       # 结构化日志
```

---

## 常见问题

**端口占用** → `python app.py --port 8080`
**数据库连接失败** → 检查 `DATABASE_URL`。使用默认本地数据库时，确认 Docker Desktop 正在运行，且 `POSTGRES_HOST_PORT` 未被占用。
**天气不可用** → 检查后端是否能访问 `api.open-meteo.com` 和 `geocoding-api.open-meteo.com`，并核对旅行日期是否在预报覆盖范围内。
**酒店没有实时报价** → 查看结果顶部的酒店来源和降级原因，并检查 `SERPAPI_API_KEY` 是否已配置。
