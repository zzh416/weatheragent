---
description: 旅行预算规划，包括分项预估（机酒餐行）和优化建议
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch]
---

# 预算规划工作流

分项估算旅行费用 + 汇总 + 优化建议。

## 工作流

### Step 1: 解析需求
- `destination` / `origin` / `days` / `total_budget` / `interests`

### Step 2: 分项估算 + 优化
- **汇总计算** → 阅读 `scripts/calculate.py`（MCP budget → 本地计算降级）
- **优化分析** → 阅读 `scripts/optimize.py`（LLM 分析和建议）
- 参考 `references/cost_rules.md` 了解各地消费水平
- 参考 `references/budget_template.md` 了解标准预算模板
- 参考 `references/optimize_rules.md` 了解优化策略

### Step 3: 输出
分项预算表 + 优化建议（具体操作：如"提前X天买机票省X元"）

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/calculate.py` | 预算汇总（MCP → 本地计算） |
| 脚本 | `scripts/optimize.py` | LLM 预算分析和优化 |
| 参考 | `references/cost_rules.md` | 各地消费水平参考 |
| 参考 | `references/budget_template.md` | 标准预算模板 |
| 参考 | `references/optimize_rules.md` | 优化策略和建议 |
