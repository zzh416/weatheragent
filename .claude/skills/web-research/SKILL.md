---
description: 联网搜索旅行相关信息（政策/签证/攻略等）+ 知识问答
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch]
---

# 联网调研工作流

联网搜索最新旅行信息 + LLM 知识问答，覆盖签证、文化、安全、穿衣、消费等。

## 工作流

### Step 1: 确定主题
签证/文化/安全/穿衣/节日/消费/交通 — 可一个或多个方向。

### Step 2: 执行搜索
- **联网搜索** → 阅读 `scripts/search.py`（DuckDuckGo MCP → LLM 降级）
- **知识问答** → 阅读 `scripts/query.py`（纯 LLM 推理）
- 参考 `references/search_rules.md` 和 `references/knowledge_rules.md`

### Step 3: 整理输出
分类整理，标注来源，标出不确定项，提供可操作清单。

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/search.py` | 联网搜索（DuckDuckGo） |
| 脚本 | `scripts/query.py` | LLM 知识问答 |
| 参考 | `references/search_rules.md` | 搜索策略和时效性建议 |
| 参考 | `references/knowledge_rules.md` | 知识查询规则 |
