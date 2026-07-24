# Error Recovery Infrastructure

## 概述

Error Recovery 是旅行规划助手的错误恢复基础设施子系统，负责：

- **错误收集** — 统一捕获 Agent/Skill/MCP/LLM 各层错误
- **执行追踪** — 记录 Agent→Skill→MCP→Tool→LLM 完整调用链
- **错误分析** — 自动分类错误、推断根因、给出修复建议
- **持久化存储** — JSON 格式保存到 `logs/errors/` 和 `logs/traces/`

当前阶段：**只收集和分析，不自动修复。** 为后续 SelfHealingAgent 提供数据基础。

## 目录结构

```
error_recovery/
├── __init__.py          # 导出 + 初始化
├── models.py            # Pydantic 数据模型
├── collector.py         # 错误收集器（capture_error 统一入口）
├── logger.py            # 持久化日志（JSON 文件）
├── trace_manager.py     # 执行链路追踪（contextvars 协程安全）
├── storage.py           # 存储抽象层（文件 / 预留 DB/Redis/Vector）
├── analyzer.py          # 错误分析器（只分析不修复）
└── README.md            # 本文件

logs/
├── errors/              # 错误日志 {date}.jsonl
└── traces/              # 追踪记录 {trace_id}.json
```

## 快速开始

### 1. 应用启动时初始化

```python
from travel_agent.error_recovery import init_error_recovery

init_error_recovery()
```

### 2. 在 Agent 中捕获错误

```python
from travel_agent.error_recovery import get_collector

try:
    result = await self.skill_loader.execute(skill_name, args, context)
except BaseException as e:
    get_collector().capture_error(e, agent_name=self.name, skill_name=skill_name)
```

### 3. 记录执行链路

```python
from travel_agent.error_recovery import TraceManager, get_trace_manager

manager = get_trace_manager()
async with manager.trace(session_id="abc123", task="查询上海天气") as trace:
    trace.add_step("agent", "WeatherAgent", status="running")
    # ... do work ...
    trace.add_step("skill", "weather_current", status="success", elapsed_ms=1234)
```

### 4. 分析错误

```python
from travel_agent.error_recovery import get_analyzer

analyzer = get_analyzer()
summary = analyzer.get_session_summary()
# {"total_errors": 3, "by_type": {"mcp_error": 2, "skill_error": 1}, ...}

for analysis in analyzer.analyze_session():
    print(f"[{analysis.severity}] {analysis.root_cause}")
    print(f"  建议: {analysis.suggestion}")
```

## 集成方式

当前通过以下3个文件的最小修改接入现有系统：

| 文件 | 修改 | 行数 |
|------|------|------|
| `travel_agent/__init__.py` | 启动时调用 `init_error_recovery()` | +2行 |
| `agents/base.py` | `execute_skill()` 中加错误捕获 + trace 钩子 | +5行 |
| `skills/loader.py` | `execute()` 中加错误捕获 | +2行 |

## 数据格式

### ErrorRecord (logs/errors/2026-05-31.jsonl)

```json
{"error_id":"a1b2c3d4e5f6","timestamp":"2026-05-31T07:11:28Z","error_type":"skill_error","agent_name":"weather","skill_name":"weather_current","exception_type":"CancelledError","message":"Skill 'weather_current' 执行被取消","traceback":"...","context_snapshot":{"city":"上海"}}
```

### TraceRecord (logs/traces/abc123.json)

```json
{"trace_id":"abc123","session_id":"x1y2z3","task_summary":"查询上海天气","steps":[{"seq":1,"type":"agent","name":"WeatherAgent","status":"success","elapsed_ms":2500},{"seq":2,"type":"skill","name":"weather_current","status":"failed","elapsed_ms":1200,"error":"MCP连接失败"}],"status":"failed","error_count":1}
```

## 未来扩展

- `RootCauseAgent` — 利用 LLM 深度分析错误根因
- `RepairAgent` — 根据分析结果自动修复代码
- `RetryAgent` — 智能重试（指数退避 + 条件判断）
- `SelfHealingAgent` — 综合以上能力的自愈 Agent
