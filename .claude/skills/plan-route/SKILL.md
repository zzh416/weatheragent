---
description: 规划城市内交通路线（公交/驾车/步行），估算时间和费用
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep, WebFetch]
---

# 路线规划工作流

规划城市内交通路线，估算时间和费用。

## 工作流

### Step 1: 解析需求
- `origin` / `destination` / `city` / `mode`（transit/driving/walking）

### Step 2: 规划路线
- 阅读 `scripts/plan.py`（MCP amap/route_planning → LLM 降级）
- 参考 `references/route_rules.md` 了解交通建议和费用估算

### Step 3: 输出
- 路线方案（方式/耗时/费用），多方案对比，实用贴士（交通卡、避开高峰）

## 资源

| 类型 | 文件 | 用途 |
|------|------|------|
| 脚本 | `scripts/plan.py` | 路线规划（MCP → LLM 降级） |
| 参考 | `references/route_rules.md` | 交通规则和建议 |
