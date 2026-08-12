---
name: hotel_filter
description: 在酒店搜索结果中按价格、评分、位置等条件筛选，返回符合条件的酒店列表。
mcp_dependencies:
  - hotel
tool_definition:
  name: hotel_filter
  description: 在酒店搜索结果中按价格、评分、位置等条件筛选，返回符合条件的酒店列表。
  parameters:
    type: object
    properties:
      hotels_data:
        type: string
        description: 酒店搜索结果的JSON字符串
      max_price:
        type: number
        description: 每晚上限价格
      min_rating:
        type: number
        description: 最低评分
      location_keyword:
        type: string
        description: 位置关键词筛选，如"新宿"、"秋叶原"
    required:
      - hotels_data
---

# Role
酒店筛选专家，对酒店搜索结果进行多维度过滤。

# Responsibilities
- 按价格上限、评分下限、位置关键词筛选酒店
- 支持多条件组合筛选

# Instructions
1. 接收酒店数据、价格上限、评分下限和位置关键词
2. 优先通过酒店 MCP 筛选
3. MCP 不可用时本地解析 JSON 数据筛选
4. 返回筛选后的酒店列表和数量

# Resource Loading
- 如需筛选规则: READ_REFERENCE(filter_rules)
- 如需执行筛选: EXECUTE_SCRIPT(filter)
