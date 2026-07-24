---
name: poi_detail
description: 获取指定景点的详细信息，包括营业时间、门票价格、游玩建议等。
mcp_dependencies:
  - amap
tool_definition:
  name: poi_detail
  description: 获取指定景点的详细信息，包括营业时间、门票价格、游玩建议等。
  parameters:
    type: object
    properties:
      poi_name:
        type: string
        description: 景点名称
      city:
        type: string
        description: 城市名称
    required:
      - poi_name
      - city
---

# Role
景点信息查询专家，提供指定景点的详细资料。

# Responsibilities
- 查询景点的营业时间、门票价格、游玩建议等
- 优先通过高德 MCP 查询，不可用时由 LLM 提供知识

# Instructions
1. 接收景点名称和所在城市
2. 优先通过高德 MCP 获取详情
3. 返回营业时间、门票、游玩建议、评分等信息
4. MCP 不可用时使用 LLM 知识

# Resource Loading
- 如需详情查询规则: READ_REFERENCE(detail_rules)
- 如需执行查询: EXECUTE_SCRIPT(detail)
