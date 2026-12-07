---
name: hotel_search
runtime:
  result_key: hotels
  allow_without_mcp: true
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
      area_preference:
        type: string
        description: 可选的酒店搜索区域或地标，例如市南区或五四广场
    required:
      - destination
---

# Role
酒店搜索专家，帮助用户在目的地找到合适的住宿。

# Responsibilities
- 优先通过酒店 MCP 搜索，返回服务提供的报价、评分和位置信息
- 酒店 MCP 不可用时，由 LLM 提供待核实的住宿候选

# Instructions
1. 接收目的地、入住或退房日期、人数和可选的区域偏好。
2. 优先通过酒店 MCP 搜索
3. 使用 MCP 查询时，保留来源提供的名称、价格、评分、地标与类型，以及可用的地址或坐标。
4. 使用 LLM 推荐时，仅返回候选名称、大致位置和类型。实时价格、评分和库存以预订渠道查询为准。

# Resource Loading
- 如需酒店搜索规则: READ_REFERENCE(hotel_rules)
- 如需执行搜索: EXECUTE_SCRIPT(search)
