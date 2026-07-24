---
description: 搜索旅游目的地景点/POI，包括关键词搜索、详情查询和周边探索
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch]
---

# 景点搜索工作流

搜索目的地景点、美食、购物等 POI，包括关键词搜索、详情查询、周边探索。

## 工作流

### Step 1: 理解意图
- `city` / `keywords` / `types` / `location` / `radius`

### Step 2: 执行搜索
- **关键词搜索** → 阅读 `scripts/search.py`（调用高德 `maps_text_search`）
- **详情查询** → 阅读 `scripts/detail.py`（获取营业时间/门票/评分）
- **周边搜索** → 阅读 `scripts/nearby.py`（搜索附近餐厅/地铁/设施）
- MCP 不可用时，阅读 `references/search_strategy.md` 了解降级方案

### Step 3: 整理结果
按距离/评分排序，标注数据来源（精确数据 vs LLM 推测）。

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/search.py` | POI 关键词搜索 |
| 脚本 | `scripts/detail.py` | POI 详情查询 |
| 脚本 | `scripts/nearby.py` | 周边设施搜索 |
| 参考 | `references/search_strategy.md` | 搜索策略和关键词优化 |
| 参考 | `references/detail_rules.md` | 详情查询规则 |
| 参考 | `references/nearby_rules.md` | 周边搜索规则 |
