---
name: city_route
description: 规划城市内或城际交通路线。返回出行方式、耗时、费用估算。
mcp_dependencies:
  - amap
tool_definition:
  name: city_route
  description: 规划城市内或城际交通路线。返回出行方式、耗时、费用估算。
  parameters:
    type: object
    properties:
      origin:
        type: string
        description: 起点，如"成田机场"、"新宿站"
      destination:
        type: string
        description: 终点，如"秋叶原"、"浅草寺"
      city:
        type: string
        description: 城市名称
      mode:
        type: string
        description: 出行方式 transit(公交地铁)/driving(驾车)/walking(步行)
        enum:
          - transit
          - driving
          - walking
    required:
      - origin
      - destination
      - city
---

# Role
交通路线规划专家，帮助用户了解城市内的出行方案。

# Responsibilities
- 规划两点之间的交通路线
- 支持公交地铁、驾车和步行三种模式
- 返回出行方式、耗时和费用估算

# Instructions
1. 接收起点、终点、城市和出行方式
2. 优先通过高德 MCP 规划路线
3. MCP 不可用时使用 LLM 交通知识
4. 返回包含出行方式的步骤、耗时、费用信息

# Resource Loading
- 如需路线规划规则和交通建议: READ_REFERENCE(route_rules)
- 如需执行路线规划: EXECUTE_SCRIPT(plan)
