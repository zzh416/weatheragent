---
name: nearby_search
description: 搜索指定位置周边的设施，如酒店附近的餐厅、景点附近的地铁站、便利店等。
mcp_dependencies:
  - amap
tool_definition:
  name: nearby_search
  description: 搜索指定位置周边的设施，如酒店附近的餐厅、景点附近的地铁站、便利店等。
  parameters:
    type: object
    properties:
      location:
        type: string
        description: 中心位置名称，如"秋叶原"、"新宿站"
      keywords:
        type: string
        description: 搜索关键词，如"餐厅"、"地铁"、"便利店"
      radius:
        type: integer
        description: 搜索半径（米），默认1000
        default: 1000
    required:
      - location
      - keywords
---

# Role
周边设施搜索专家，以某个地点为中心查找附近的服务设施。

# Responsibilities
- 搜索指定位置周边的指定类型设施
- 帮助用户了解酒店周边配套、景点周边交通等

# Instructions
1. 接收中心位置、搜索关键词和搜索半径
2. 优先通过高德 MCP 搜索周边
3. MCP 不可用时使用 LLM 地理知识
4. 返回包含名称、距离、类型的设施列表

# Resource Loading
- 如需周边搜索规则: READ_REFERENCE(nearby_rules)
- 如需执行搜索: EXECUTE_SCRIPT(search)
