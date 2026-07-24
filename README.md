# AI 旅行智能助手 — 操作手册

## 项目简介

AI 旅行智能助手 是一个基于 Multi-Agent + MCP 架构的旅行规划系统。输入自然语言描述（如"7月去东京玩5天，预算8000"），系统自动完成需求分析、天气查询、景点搜索、酒店推荐、航班查询、预算规划、行程生成和质量评估，输出一份完整的旅行攻略。

**技术栈：** Python 3.10+ / Streamlit / 通义千问 (Qwen-Plus) / MCP 协议 / SQLite

---

## 快速开始

### 1. 环境准备

```bash
# 创建虚拟环境
python -m venv .venv

# 激活虚拟环境
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# 安装依赖
pip install -r travel_agent/requirements.txt
```

### 2. 配置 API Key

```bash
# 复制配置模板
cp .env.example .env

# 编辑 .env 填入真实 API Key
# 必填: DASHSCOPE_API_KEY（通义千问）
# 可选: OPENWEATHER_API_KEY, SERPAPI_API_KEY, AMAP_API_KEY
```

API Key 获取地址：

| 服务 | 用途 | 获取地址 |
|------|------|----------|
| DashScope | LLM 对话 | https://dashscope.console.aliyun.com/ |
| OpenWeatherMap | 天气查询 | https://openweathermap.org/api |
| 高德地图 | POI搜索/路线规划 | https://console.amap.com/ |
| SerpAPI | 酒店/航班搜索 | https://serpapi.com/ |

> 最小配置只需要 `DASHSCOPE_API_KEY`，其余服务不可用时系统会自动降级。

### 3. 启动

```bash
# 默认启动（端口 8501）
python app.py

# 指定端口
streamlit run travel_agent/ui/app.py --server.port 8080
```

启动后浏览器访问 `http://localhost:8501`。

---

## 使用指南

### 对话输入

在底部聊天框输入你的旅行需求，使用自然语言即可。例如：

- "我准备7月去东京玩5天，预算8000元，喜欢动漫和美食，帮我规划"
- "下周去北京出差3天，帮我看看天气和酒店"
- "暑假带家人去曼谷玩7天，预算12000，推荐适合亲子的行程"

### 结果解读

系统会展示以下内容：

| Tab | 内容 |
|-----|------|
| 天气 | 目的地天气预报，含逐日温度和天气图标 |
| 酒店 | 推荐酒店列表，含价格、评分、位置 |
| 交通 | 航班/路线信息，含价格、时长、经停 |
| 预算 | 费用饼图，机票+住宿+餐饮交通分项 |
| 行程 | 逐日安排（上午/中午/下午/晚上），含交通和贴士 |
| 信息 | 联网搜索结果（签证政策、消费水平等） |
| 建议 | 穿衣指南、文化禁忌、安全提醒、打包清单 |
| Trace | Agent 调用链追踪，显示每个步骤耗时 |
| 日志 | 详细的系统执行日志 |
| 错误 | 错误分析和自动恢复记录 |

### 评分体系

系统会对行程进行 5 项检查（每项 0-20 分，满分 100）：

- **时间冲突** — 各时段安排是否重叠
- **路线合理性** — 同一天景点距离是否合理
- **天气风险** — 是否考虑了雨天等天气影响
- **预算超支** — 总费用是否在预算内
- **营业时间** — 行程是否在景点开放时间内

评分低于阈值（默认 70 分）会自动触发精炼优化。

---

## 项目结构

```
weatheragent/
├── app.py                    # 启动入口
├── .env                      # API Key 配置（不提交）
├── .env.example              # 配置模板
├── .gitignore
├── travel_agent/
│   ├── config.py             # 全局配置
│   ├── agents/               # 8 个 Agent（天气/景点/酒店/路线/搜索/预算/行程/建议）
│   ├── skills/               # 16 个 Skill（可执行脚本+参考知识）
│   │   ├── loader.py         # Skill 渐进式加载器
│   │   ├── weather_current/
│   │   ├── poi_search/
│   │   ├── hotel_search/
│   │   ├── flight_search/
│   │   └── ...
│   ├── mcp_clients/          # MCP Client 管理
│   ├── mcp_servers/          # MCP Server 实现
│   ├── llm/                  # LLM 客户端
│   ├── memory/               # SQLite 用户记忆系统
│   ├── error_recovery/       # 错误收集+分析+自动恢复
│   ├── schema/               # 数据模型
│   ├── tools/                # 工具注册表
│   ├── ui/                   # Streamlit 界面
│   └── utils/                # 日志工具
└── logs/                     # 运行日志
    ├── errors/               # 错误日志
    ├── recoveries/           # 恢复记录
    └── traces/               # 调用链追踪
```

---

## 架构说明

### Multi-Agent 协作流程

```
用户输入 → CoordinatorAgent → PlannerAgent（需求分析）
                                  ├── WeatherAgent（天气）
                                  ├── AttractionAgent（景点）
                                  ├── HotelAgent（酒店）
                                  ├── RouteAgent（航班/路线）
                                  ├── SearchAgent（联网搜索）
                                  ├── RecommendationAgent（建议）
                                  ├── BudgetAgent（预算汇总）
                                  └── ScheduleAgent（行程生成）
                            → EvaluatorAgent（质量评估）
                            → 不合格则精炼重试
                            → 输出完整攻略
```

### Skill 系统

每个 Skill 是一个目录，包含：
- `SKILL.md` — 元数据（YAML）+ 指令
- `references/` — 参考知识（.md）
- `scripts/` — 可执行脚本（.py）

Skill 执行采用 "先 MCP 后 LLM" 的降级策略：优先调用 MCP Server 获取真实数据，失败时自动降级到 LLM 生成。

### MCP 集成

系统通过 MCP 协议连接以下外部服务：
- **amap** — 高德地图（POI搜索、周边搜索、路线规划）
- **weather** — OpenWeatherMap（当前天气、预报）
- **hotel** — 酒店搜索
- **flight** — 航班搜索
- **budget** — 预算计算
- **web_search** — 联网搜索

---

## 常见问题

### Q: 启动报 `ModuleNotFoundError: No module named 'travel_agent'`

A: 确保从项目根目录运行 `python app.py`，或者在运行 streamlit 前执行：
```bash
set PYTHONPATH=E:\weatheragent   # Windows
export PYTHONPATH=/path/to/weatheragent  # Linux/Mac
```

### Q: MCP Server 连接失败

A: MCP Server 是可选的。查看 `travel_agent/mcp_clients/config.py` 中的 `enabled` 字段，未启用的服务会自动跳过，系统会使用 LLM 降级方案。

### Q: 天气/酒店查询返回"不可用"

A: 相应 API Key 未配置或服务暂时不可用。系统会自动降级——天气使用季节常识，酒店使用 LLM 推荐。

### Q: 如何查看错误日志？

A: 在 Web 界面点击 **错误** Tab 查看会话错误分析。持久化日志在 `logs/errors/` 目录下。

### Q: WAL 模式是什么？

A: SQLite 启用了 WAL (Write-Ahead Logging) 模式，允许并发读写，提升性能。数据库文件旁会生成 `-wal` 和 `-shm` 文件，这是正常现象。
