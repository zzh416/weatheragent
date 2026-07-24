---
description: 搜索目的地酒店，按预算/位置/评分筛选，推荐最佳住宿方案
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch]
---

# 酒店搜索工作流

搜索目的地酒店 + 按条件筛选，输出最优住宿方案。

## 工作流

### Step 1: 解析需求
- `destination` / `check_in` / `check_out` / `budget_per_night` / `preferences` / `adults`

### Step 2: 搜索酒店
- **搜索** → 阅读 `scripts/search.py`（MCP hotel/search_hotels，SerpAPI）
- **筛选** → 阅读 `scripts/filter.py`（按价格/评分/位置过滤）
- API 不可用时参考 `references/hotel_rules.md` 和 `references/filter_rules.md` 降级

### Step 3: 输出推荐
酒店列表（名称/价格/评分/位置），标注"近地铁""含早餐"等标签。

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/search.py` | 酒店搜索（MCP → LLM 降级） |
| 脚本 | `scripts/filter.py` | 按条件筛选酒店 |
| 参考 | `references/hotel_rules.md` | 酒店搜索规则 |
| 参考 | `references/filter_rules.md` | 筛选规则和策略 |
