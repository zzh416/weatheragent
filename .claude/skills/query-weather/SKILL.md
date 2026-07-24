---
description: 查询旅行目的地天气（当前天气 + 多日预报），生成出行建议
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch]
---

# 天气查询工作流

当用户询问目的地天气时，自动完成当前天气查询 + 多日预报，生成出行建议。

## 工作流

### Step 1: 解析需求
- `city` — 目的地城市
- `days` — 预报天数（默认 5 天）

### Step 2: 查询天气
参考下面的脚本和知识库：
- **当前天气** → 阅读 `scripts/current.py`，了解 OpenWeatherMap API 调用方式
- **多日预报** → 阅读 `scripts/forecast.py`，了解预报聚合逻辑
- 如果 API 不可用，阅读 `references/weather_rules.md` 和 `references/forecast_rules.md` 了解降级策略

### Step 3: 生成报告
- 当前天气（温度、体感、湿度、状况）
- 逐日预报 + 出行建议（穿衣、雨具、防晒）

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/current.py` | 当前天气 MCP 调用 |
| 脚本 | `scripts/forecast.py` | 多日预报 MCP 调用 |
| 参考 | `references/weather_rules.md` | 天气查询规则和输出格式 |
| 参考 | `references/forecast_rules.md` | 预报规则和出行建议 |
