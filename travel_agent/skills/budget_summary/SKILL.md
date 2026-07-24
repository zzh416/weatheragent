---
name: budget_summary
description: 汇总旅行各项费用（机票、酒店、餐饮、门票、交通），计算总预算和人均费用。
mcp_dependencies:
  - budget
tool_definition:
  name: budget_summary
  description: 汇总旅行各项费用（机票、酒店、餐饮、门票、交通），计算总预算和人均费用。
  parameters:
    type: object
    properties:
      flight_cost:
        type: number
        description: 机票总费用
      hotel_cost:
        type: number
        description: 酒店总费用
      days:
        type: integer
        description: 旅行天数
      travelers:
        type: integer
        description: 出行人数
        default: 1
      destination:
        type: string
        description: 目的地
      extra_costs:
        type: string
        description: 额外费用JSON字符串
    required:
      - flight_cost
      - hotel_cost
      - days
---

# Role
旅行预算汇总专家，估算并汇总所有旅行费用。

# Responsibilities
- 根据机票、酒店和目的地消费水平，估算餐饮、交通、门票等杂费
- 计算总预算和人均费用

# Instructions
1. 接收机票费用、酒店费用、天数、人数和目的地
2. 优先通过预算 MCP 计算
3. MCP 不可用时根据消费水平参考值本地估算
4. 返回分项费用和总计

# Resource Loading
- 如需各地消费水平参考: READ_REFERENCE(cost_rules)
- 如需预算模板: READ_REFERENCE(budget_template)
- 如需执行计算: EXECUTE_SCRIPT(calculate)
