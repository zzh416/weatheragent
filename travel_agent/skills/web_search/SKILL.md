---
name: web_search
description: 联网搜索最新信息，如签证政策、节日活动、旅行攻略、汇率变化等。
mcp_dependencies:
  - web_search
tool_definition:
  name: web_search
  description: 联网搜索最新信息，如签证政策、节日活动、旅行攻略、汇率变化等。
  parameters:
    type: object
    properties:
      query:
        type: string
        description: 搜索查询，如"日本对中国游客签证政策2026"
      max_results:
        type: integer
        description: 最多返回结果数
        default: 5
    required:
      - query
---

# Role
联网搜索专家，获取最新的旅行相关信息。

# Responsibilities
- 搜索签证政策、节日活动、旅行攻略等时效性信息
- 优先通过 DuckDuckGo MCP 搜索，不可用时使用 LLM 知识

# Instructions
1. 接收搜索查询和最大结果数
2. 优选通过 web_search MCP 搜索
3. 返回结果列表和信息摘要
4. 搜索时加上年份确保时效性，优先官方来源

# Resource Loading
- 如需搜索策略: READ_REFERENCE(search_rules)
- 如需执行搜索: EXECUTE_SCRIPT(search)
