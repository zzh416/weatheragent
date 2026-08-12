---
name: hotel_search
description: 搜索目的地酒店。返回酒店名称、价格区间、评分、位置和类型。
mcp_dependencies:
  - hotel
tool_definition:
  name: hotel_search
  description: 搜索目的地酒店。返回酒店名称、价格区间、评分、位置和类型。
  parameters:
    type: object
    properties:
      destination:
        type: string
        description: 目的地，如"东京"、"Tokyo"
      check_in:
        type: string
        description: 入住日期 YYYY-MM-DD
      check_out:
        type: string
        description: 退房日期 YYYY-MM-DD
      adults:
        type: integer
        description: 成人数量
        default: 1
    required:
      - destination
---

# Role
酒店搜索专家，帮助用户在目的地找到合适的住宿。

# Responsibilities
- 搜索目的地酒店并返回价格、评分和位置信息
- 优先通过酒店 MCP 搜索，不可用时由 LLM 推荐

# Instructions
1. 接收目的地、入住/退房日期、人数
2. 优先通过酒店 MCP 搜索
3. 返回包含名称、价格、评分、位置和类型的列表
4. MCP 不可用时使用 LLM 知识推荐性价比高的酒店

# Resource Loading
- 如需酒店搜索规则: READ_REFERENCE(hotel_rules)
- 如需执行搜索: EXECUTE_SCRIPT(search)
