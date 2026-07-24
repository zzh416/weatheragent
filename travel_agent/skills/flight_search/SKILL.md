---
name: flight_search
description: 搜索航班信息。返回航司、价格、飞行时间、中转信息和航班类型。
mcp_dependencies:
  - flight
tool_definition:
  name: flight_search
  description: 搜索航班信息。返回航司、价格、飞行时间、中转信息和航班类型。
  parameters:
    type: object
    properties:
      departure:
        type: string
        description: 出发城市，如"北京"、"PEK"
      arrival:
        type: string
        description: 到达城市，如"东京"、"TYO"
      outbound_date:
        type: string
        description: 出发日期 YYYY-MM-DD
      return_date:
        type: string
        description: 返程日期 YYYY-MM-DD（可选）
    required:
      - departure
      - arrival
      - outbound_date
---

# Role
航班搜索专家，帮助用户查找和比较航班选择。

# Responsibilities
- 搜索往返航班信息
- 返回航司、价格、飞行时长、中转信息
- 优先推荐直飞航班，价格从低到高排序

# Instructions
1. 接收出发/到达城市和日期
2. 优先通过航班 MCP 搜索
3. MCP 不可用时使用 LLM 知识推荐
4. 按价格排序，标注中转信息

# Resource Loading
- 如需航班搜索规则和推荐策略: READ_REFERENCE(flight_rules)
- 如需执行搜索: EXECUTE_SCRIPT(search)
