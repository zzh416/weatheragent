---
description: 搜索航班/机票信息，比较价格，推荐最优出行方案
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch]
---

# 航班搜索工作流

搜索航班、预估价格、推荐最优出行方案。

## 工作流

### Step 1: 解析需求
- `departure_city` / `destination` / `date_range` / `passengers` / `cabin_class`

### Step 2: 搜索航班
- 阅读 `scripts/search.py`（MCP flight/search_flights，SerpAPI）
- 参考 `references/flight_rules.md` 了解推荐策略和价格预估
- API 不可用时用 LLM + WebSearch 降级

### Step 3: 输出
航司/时间/价格，预订建议（最佳购买窗口），标注数据来源。

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/search.py` | 航班搜索（MCP → LLM 降级） |
| 参考 | `references/flight_rules.md` | 航班推荐策略 |
