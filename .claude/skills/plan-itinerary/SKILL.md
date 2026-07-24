---
description: 根据天气/景点/酒店/预算数据，生成完整的逐日旅行行程安排，并进行质量评估
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch]
---

# 行程规划工作流

综合分析天气、景点、酒店、交通、预算数据，生成逐日行程并评估质量。

## 工作流

### Step 1: 收集数据
先调用其他 skill 并行收集：
- **天气** → `query-weather`
- **酒店** → `search-hotel`
- **景点** → `search-poi`
- **交通** → `search-flight` + `plan-route`
- **预算** → `plan-budget`
- **调研** → `web-research`

### Step 2: 生成行程
- 阅读 `scripts/generate.py`（LLM 生成逐日行程）
- 参考 `references/planning_principles.md`（五大生成原则）
- 参考 `references/daily_template.md`（每日模板）
- 每天分上午/下午/晚上，标注地点、交通、贴士

### Step 3: 优化顺序
- 阅读 `scripts/optimize.py`（同区域景点合并，减少往返）
- 参考 `references/optimize_rules.md`

### Step 4: 质量评估
- 阅读 `scripts/evaluate.py`（5 项检查，每项 0-20 分）
- 参考 `references/evaluate_rules.md`
- 总分 ≥ 70 通过，否则返回优化

### Step 5: 输出攻略
Markdown 格式完整攻略（预算表 + 逐日行程 + 美食推荐 + 贴士）

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/generate.py` | LLM 生成逐日行程 |
| 脚本 | `scripts/optimize.py` | 行程顺序优化 |
| 脚本 | `scripts/evaluate.py` | 5 项质量评估 |
| 参考 | `references/planning_principles.md` | 行程生成五大原则 |
| 参考 | `references/daily_template.md` | 每日行程模板 |
| 参考 | `references/optimize_rules.md` | 优化策略 |
| 参考 | `references/evaluate_rules.md` | 评估维度和标准 |
