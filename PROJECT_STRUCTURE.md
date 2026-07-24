# AI 旅行智能助手 — 项目结构文档

## 项目概述

基于 Multi-Agent + MCP (Model Context Protocol) 架构的 AI 旅行规划系统。用户输入自然语言需求，系统自动分解任务、调用外部服务、并行查询、整合结果，输出包含天气/景点/酒店/航班/预算/行程/建议的完整旅行攻略。

**技术栈**: Python 3.10+ / Streamlit / Qwen-Plus / MCP / SQLite

---

## 目录树

```
weatheragent/
├── app.py                              # 启动入口
├── README.md                           # 操作手册
├── PROJECT_STRUCTURE.md                # 本文档
├── .env                                # API Key（不提交）
├── .env.example                        # API Key 模板
├── .gitignore
├── .claude/                            # Claude Code 配置
│   ├── settings.local.json
│   └── skills/                         # Claude Code 可复用工作流 Skill
│       ├── code-repair/                #   代码检查修复
│       ├── query-weather/              #   天气查询
│       ├── search-poi/                 #   景点搜索
│       ├── search-hotel/               #   酒店搜索
│       ├── search-flight/              #   航班搜索
│       ├── plan-route/                 #   路线规划
│       ├── web-research/               #   联网调研
│       ├── plan-budget/                #   预算规划
│       └── plan-itinerary/             #   行程规划
├── logs/                               # 运行日志
│   ├── errors/                         #   错误日志
│   ├── recoveries/                     #   恢复记录
│   └── traces/                         #   调用链追踪
└── travel_agent/                       # 主应用包
    ├── config.py                       # 全局配置 + API Key 管理
    ├── requirements.txt                # Python 依赖
    ├── __init__.py
    ├── agents/                         # Multi-Agent 系统
    │   ├── base.py                     #   Agent 基类
    │   ├── coordinator_agent.py        #   协调器（总控）
    │   ├── planner.py                  #   规划器（4 步编排）
    │   ├── weather_agent.py            #   天气 Agent
    │   ├── attraction_agent.py         #   景点 Agent
    │   ├── hotel_agent.py              #   酒店 Agent
    │   ├── route_agent.py              #   交通 Agent
    │   ├── search_agent.py             #   搜索 Agent
    │   ├── budget_agent.py             #   预算 Agent
    │   ├── schedule_agent.py           #   行程 Agent
    │   ├── recommendation_agent.py     #   建议 Agent
    │   └── evaluator_agent.py          #   评估 Agent
    ├── skills/                         # Skill 系统（运行时可执行模块）
    │   ├── loader.py                   #   SkillLoader（渐进式加载器）
    │   ├── __init__.py
    │   ├── weather_current/            #   当前天气
    │   ├── weather_forecast/           #   天气预报
    │   ├── poi_search/                 #   POI 搜索
    │   ├── poi_detail/                 #   POI 详情
    │   ├── nearby_search/              #   周边搜索
    │   ├── hotel_search/               #   酒店搜索
    │   ├── hotel_filter/               #   酒店筛选
    │   ├── flight_search/              #   航班搜索
    │   ├── city_route/                 #   路线规划
    │   ├── web_search/                 #   联网搜索
    │   ├── knowledge_query/            #   知识查询
    │   ├── budget_summary/             #   预算汇总
    │   ├── budget_optimize/            #   预算优化
    │   ├── itinerary_generate/         #   行程生成
    │   ├── itinerary_optimize/         #   行程优化（已跳过）
    │   └── itinerary_evaluate/         #   行程评估
    ├── mcp_clients/                    # MCP 客户端管理
    │   ├── manager.py                  #   MCPClientManager（连接/调用/释放）
    │   └── config.py                   #   MCP Server 配置（地址、启动命令）
    ├── mcp_servers/                    # MCP Server 实现
    │   ├── weather_server.py           #   天气服务（OpenWeatherMap）
    │   ├── hotel_server.py             #   酒店服务（SerpAPI）
    │   ├── flight_server.py            #   航班服务（SerpAPI）
    │   ├── budget_server.py            #   预算/汇率服务
    │   └── airport_mapper.py           #   机场代码映射
    ├── llm/                            # LLM 客户端
    │   └── client.py                   #   Qwen-Plus 调用封装
    ├── memory/                         # 用户记忆系统
    │   ├── profile_store.py            #   SQLite 持久化（WAL 模式）
    │   ├── profile_builder.py          #   用户画像构建
    │   ├── user_profiles.db            #   数据库文件
    │   └── __init__.py                 #   MemoryManager 统一入口
    ├── schema/                         # 数据模型
    │   └── response.py                 #   AgentResult, SkillMeta 等
    ├── tools/                          # 工具注册
    │   ├── registry.py                 #   ToolRegistry
    │   ├── base.py                     #   工具基类
    │   ├── weather_tools.py            #   天气工具
    │   ├── hotel_tools.py              #   酒店工具
    │   ├── flight_tools.py             #   航班工具
    │   └── budget_tools.py             #   预算工具
    ├── ui/                             # 用户界面
    │   ├── app.py                      #   Streamlit 主页面
    │   └── components.py               #   可视化组件（图表/卡片等）
    ├── utils/                          # 工具类
    │   └── logger.py                   #   结构化日志（AgentLogger）
    └── error_recovery/                 # 错误恢复子系统
        ├── __init__.py                  #   统一入口 + 初始化
        ├── models.py                    #   数据模型（ErrorRecord 等）
        ├── collector.py                 #   错误收集器
        ├── analyzer.py                  #   错误分析器
        ├── logger.py                    #   错误日志写入
        ├── storage.py                   #   文件存储（errors/traces）
        ├── retry_manager.py            #   重试管理器
        ├── trace_manager.py            #   调用链追踪
        ├── recovery_reporter.py        #   恢复报告生成
        ├── error_memory.py             #   错误记忆（跨会话）
        └── recovery_agent/             #   恢复子 Agent
            ├── SKILL.md
            ├── scripts/
            │   ├── classify.py         #   错误分类
            │   ├── recover.py          #   自动恢复
            │   └── retry.py            #   重试执行器
            └── references/
```

---

## 模块详解

### 1. 入口层

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `app.py` | 项目根启动脚本，`python app.py` 一键启动 Streamlit | 简单直接，支持 `--port` 指定端口 | 异常处理较简单 |
| `.env` | API Key 存储，不提交 Git | 使用 `python-dotenv` 加载 | — |
| `.gitignore` | 排除 `.env` / `__pycache__` / `*.db` / `logs/` / `.venv/` | 完整的排除规则 | — |

### 2. 配置层

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `config.py` | 全局配置：LLM 参数、API Key、Agent 阈值、路径 | `pathlib.Path` 自动定位项目根；`load_dotenv()` 统一管理密钥 | MCP 超时参数 `MCP_TIMEOUT=30` 未在所有 Server 中生效 |

### 3. Multi-Agent 系统 (`agents/`)

**架构**: Coordinator → Planner（4 步编排）→ 8 个子 Agent 并行/串行执行 → Evaluator 评估

**亮点**:
- Planner 将规划分为 4 步：需求分析 → 并行查询 → 预算汇总 → 行程生成
- Phase 1 使用 `asyncio.gather` 并行执行 6 个 Agent（天气/景点/酒店/交通/搜索/建议）
- Phase 1 每个任务有 `asyncio.wait_for(60s)` 超时保底，避免单个慢 Agent 阻塞全局
- 评估不合格自动精炼重试（最多 2 轮）

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `base.py` | Agent 基类：Skill 执行、日志、Trace 事件 | 良好的模板方法模式；集成了 SkillLoader 和 MCP | `execute_skill` 每次重新 resolve skill name 和 script name |
| `coordinator_agent.py` | 总控：连接 MCP → 调用 Planner → 评估 → 精炼 | 完整的生命周期管理；每个步骤有日志和耗时统计 | 评估跳过逻辑有 bug：数据不完整时直接跳过而非降级评估 |
| `planner.py` | 4 步规划器：需求提取 → 并行查询 → 预算 → 最终回答 | `asyncio.wait_for` 超时 + 异常捕获；prompt 数据清理压缩 | Step 顺序执行（1→2→3→4），Step 3 和 Step 4 其实可以并行 |
| `weather_agent.py` | 调用 `weather_current` + `weather_forecast` | 并行化两个 Skill 调用（原串行改 gather） | OpenWeatherMap 在国内不可达，结果多为 error |
| `attraction_agent.py` | 调用 `poi_search` 查景点 | LLM 自动生成搜索关键词 | 高德 API 对"东京"返回国内城市（可能是 key 类型限制） |
| `hotel_agent.py` | 调用 `hotel_search` + `hotel_filter` | MCP → LLM 降级策略 | SerpAPI key 已失效，降级数据不稳定 |
| `route_agent.py` | 调用 `flight_search` 查航班 | — | 同样 SerpAPI 失效 |
| `search_agent.py` | 并行执行 5 个知识查询 + 联网搜索 | 多主题并行搜索，覆盖全面 | 5 个 LLM 调用同时发起，可能触发 API 限流 |
| `budget_agent.py` | 调用 `budget_summary` + `budget_optimize` | 本地计算 + LLM 优化双保险 | 汇率 API 结果未有效利用 |
| `schedule_agent.py` | 调用 `itinerary_generate` 生成行程 | 数据清理（过滤 error JSON）；跳过无意义的 optimize 步骤 | 行程质量依赖上游数据质量 |
| `recommendation_agent.py` | 调用 4 个 `knowledge_query`（穿衣/文化/安全/打包） | 覆盖旅行准备的全部维度 | 4 个独立 LLM 调用可合并为 1 个 |
| `evaluator_agent.py` | 5 项评分（时间/路线/天气/预算/营业时间） | 结构化的评分维度；不合格触发精炼 | 评分依赖 LLM，缺乏精确的数学校验 |

### 4. Skill 系统 (`skills/`)

**架构**: SkillLoader（5 级渐进式加载）+ exec 编译执行

**亮点**:
- **渐进式加载**: Level 1(扫描) → Level 2(元数据) → Level 3(参考知识) → Level 4(脚本源码) → Level 5(编译执行)，按需加载
- **MCP → LLM 降级**: `try_mcp_or_llm()` 自动优先 MCP 真实数据，失败时 LLM 生成 fallback
- **exec 命名空间注入**: 将 `async_llm_json` / `logger` / `try_mcp_or_llm` 注入 exec_globals，Skill 脚本无需 import
- **错误收集**: `_capture_skill_error()` 将执行错误写入 Error Recovery 系统

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `loader.py` | SkillLoader 核心 | 5 级加载 + 函数注入 + 编译缓存 + 错误收集 | exec 编译有安全隐患（已信任内部代码）；`_log_skill` 在非 exec 环境用不了 |

**16 个 Skill**（每个 = `SKILL.md` + `references/*.md` + `scripts/*.py`）：

| Skill | 功能 | MCP 依赖 | 降级方案 |
|-------|------|----------|----------|
| `weather_current` | 实时天气 | weather | LLM 常识 |
| `weather_forecast` | 多日预报 | weather | LLM 常识 |
| `poi_search` | 关键词搜索景点 | amap | LLM 推荐 |
| `poi_detail` | POI 详情 | amap | LLM 补充 |
| `nearby_search` | 周边搜索 | amap | LLM 推测 |
| `hotel_search` | 酒店搜索 | hotel | LLM 推荐 |
| `hotel_filter` | 按条件筛选 | hotel | 本地过滤 |
| `flight_search` | 航班搜索 | flight | LLM 预估 |
| `city_route` | 路线规划 | amap | LLM 推测 |
| `web_search` | 联网搜索 | web_search | 知识库 fallback |
| `knowledge_query` | 知识问答 | — | LLM 直接回答 |
| `budget_summary` | 预算计算 | budget | 本地计算 |
| `budget_optimize` | 预算优化 | — | LLM 分析和建议 |
| `itinerary_generate` | 行程生成 | — | — |
| `itinerary_optimize` | 行程优化 | — | 已跳过（无实际收益） |
| `itinerary_evaluate` | 行程评估 | — | — |

**不足**:
- `itinerary_optimize` 实际效果微小（输入≈输出），已被 schedule_agent 跳过
- 7 个 search/search/detail 类 Skill 脚本结构高度雷同（已有 `try_mcp_or_llm` 去重）
- `hotel_filter` / `budget_summary` 的 `except: pass` 缺详细异常日志（已添加 logger）

### 5. MCP 系统 (`mcp_clients/` + `mcp_servers/`)

**架构**: MCP Client Manager 同时管理多个 MCP Server 子进程，通过 `stdio` 协议通信。

**亮点**:
- 6 个 MCP Server 通过 `asyncio.gather` 并行连接
- 支持 `uvx` 和 `python` 两种启动方式
- 工具发现自动（server 启动后列出所有 tool）

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `mcp_clients/manager.py` | MCPClientManager：connect_all / call_tool / disconnect_all | 连接时自动发现工具列表；异常安全 | `amap` / `web_search` 通过 uvx 启动需要下载包，首次慢 |
| `mcp_clients/config.py` | MCP Server 配置（启动命令、环境变量） | 集中配置 | `enabled` 字段未使用 |
| `mcp_servers/weather_server.py` | OpenWeatherMap API 封装 | Session 连接池复用 | 国内网络不可达（GFW），重试改为 0 次 |
| `mcp_servers/hotel_server.py` | SerpAPI Google Hotels | — | API key 过期（400 Bad Request） |
| `mcp_servers/flight_server.py` | SerpAPI Google Flights | — | 同上 |
| `mcp_servers/budget_server.py` | 汇率转换 + 预算模板 | exchange-rate-api 免费无需 key | 汇率数据缓存缺失 |
| `mcp_servers/airport_mapper.py` | 城市名→机场代码 | 静态字典覆盖主流城市 | 数据不完整，缺乏 OAG/IATA 权威来源 |

### 6. LLM 客户端 (`llm/`)

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `client.py` | OpenAI-compatible 封装：`call_llm` / `call_llm_with_tools` / `call_llm_json` | 统一日志记录（调用耗时/token 估算/响应预览）；timeout=60s | 无速率限制（9+ 同时调用可能触发限流）；`call_llm_json` 返回未被重用的响应对象 |

### 7. 用户记忆系统 (`memory/`)

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `profile_store.py` | SQLite CRUD：用户画像/查询历史/长期记忆 | WAL 模式支持并发读写；参数化查询防注入 | 无连接池；`search_memory` 用 LIKE 模糊匹配效率低 |
| `profile_builder.py` | 基于历史查询调用 LLM 构建用户画像 | 自动提取偏好标签、消费习惯 | 依赖 LLM，首次构建慢 |
| `__init__.py` | `MemoryManager` 统一入口 | 整合 profile + queries + memories | — |
| `user_profiles.db` | SQLite 数据库 | 持久化用户数据 | 单文件，不支持分布式 |

### 8. UI 层 (`ui/`)

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `app.py` | Streamlit 主页面：聊天输入 + 结果显示 | 10 个 Tab 展示全部数据；侧边栏示例问题 | 每次对话创建新的 Coordinator 和 event loop；`asyncio.new_event_loop()` 在 Streamlit 中不够稳定 |
| `components.py` | 可视化组件：天气卡片/预算饼图/酒店卡片/行程时间线/评分/日志/Trace | 图表直观丰富 | 部分组件使用已废弃的 `use_container_width` 参数 |

### 9. 错误恢复 (`error_recovery/`)

**架构**: 收集 → 分类 → 分析 → 存储 → 报告

**亮点**:
- 完整错误生命周期管理（捕获→存储→分析→报告）
- 文件存储（JSON 格式）方便排查
- Trace 管理器记录每个 Agent 的执行步骤和耗时

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `__init__.py` | 初始化 + `add_trace_step` / `reset_trace` | 自动创建 logs 目录；单例模式 | 依赖 `get_collector()` 延迟导入 |
| `models.py` | `ErrorType` 枚举 + `ErrorRecord` / `AnalysisResult` | 清晰的数据模型 | 错误类型分类略粗（SKILL_ERROR 覆盖太多） |
| `collector.py` | 错误收集器（内存 buffer + 自动分类） | 自动根据异常类型分类 | 内存 buffer 无上限限制 |
| `analyzer.py` | 错误分析器 | 按类型聚合统计 | 缺少根因分析（只做聚合） |
| `logger.py` | 错误日志写入 | JSON 格式持久化 | — |
| `storage.py` | 文件存储（error.jsonl + trace.jsonl） | JSONL 格式追加写入效率高 | 无自动清理旧日志 |
| `retry_manager.py` | 带退避策略的重试执行 | 指数退避 + max_retries | — |
| `trace_manager.py` | 调用链追踪 | 层级结构（step/substep） | 缺少可视化 |
| `recovery_reporter.py` | 生成恢复报告（Markdown） | 会话总结 | — |
| `error_memory.py` | 跨会话错误记忆 | 避免重复错误 | — |
| `recovery_agent/` | 错误分类/恢复/重试子 Agent | 可自动重试失败的 Skill | classify 规则太简单（仅基于异常类型名） |

### 10. 其他

| 文件 | 功能 | 闪光点 | 不足 |
|------|------|--------|------|
| `tools/registry.py` | 工具注册表 | 统一管理 Function Calling 工具 | 与 Skill 系统有功能重叠 |
| `tools/base.py` | 工具基类 | — | 未被充分使用 |
| `tools/weather_tools.py` 等 | 具体工具定义 | — | 大部分逻辑已迁移到 Skill 系统 |
| `schema/response.py` | `AgentResult` / `SkillMeta` 数据类 | 清晰的数据契约 | — |
| `utils/logger.py` | `AgentLogger`：结构化日志 + 调用预览 + 数据摘要 | 支持 `llm_call` / `skill_execute` / `data` 等多种日志级别；支持 JSON 导出 | 部分 Agent 仍使用 print 而非 logger |

---

## 整体评估

### 闪光点

1. **Multi-Agent + MCP 架构设计清晰** — Planner 编排 → 子 Agent 并行执行 → Evaluator 评估，职责分明
2. **渐进式 Skill 加载** — 5 级按需加载，exec 命名空间注入，MCP→LLM 自动降级
3. **完善的错误恢复** — 收集/分析/存储/报告完整链路，支持重试和跨会话记忆
4. **性能优化措施** — 超时保底 / 并行 gatlher / prompt 压缩 / 冗余步骤跳过
5. **Skill 脚本去重** — `try_mcp_or_llm` 将 7 个雷同脚本从 ~40 行压缩到 ~20 行配置式
6. **代码安全** — SQLite WAL 模式 / API Key 统一管理 / `.gitignore` 密钥排除

### 待改进

1. **API 可用性** — OpenWeatherMap/SerpAPI 在国内不可用或 key 失效，缺少代理或国内替代方案
2. **LLM 并发控制** — 9+ 个 LLM 调用同时发起，需引入 Semaphore 限流
3. **行程评估弱** — Coordinator 中"数据不完整时直接跳过评估"绕过了质量把关
4. **MCP 连接首次慢** — `uvx` 下载环境 4 分钟（仅首次，后续有缓存）
5. **推荐 Agent 4 次独立 LLM 调用** — 可合并为 1 次 `knowledge_query` 批量返回
6. **Planner Step 3/4 串行** — 预算和行程生成没有依赖关系，可并行
7. **Streamlit 事件循环** — 每次对话 `new_event_loop()` 可能导致资源泄漏
8. **错误恢复的 `analyzer`** — 只做类型聚合，缺少根因分析能力
9. **工具注册表** — `tools/` 目录大部分功能已迁移到 Skill 系统，存在冗余
10. **数据库** — 单文件 SQLite 不支持分布式部署，`LIKE` 搜索效率随数据增长而下降
