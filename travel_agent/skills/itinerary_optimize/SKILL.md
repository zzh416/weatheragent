---
name: itinerary_optimize
description: 分析行程的交通便利性，优化景点游览顺序，减少不必要的往返和交通时间。
mcp_dependencies: []
tool_definition:
  name: itinerary_optimize
  description: 分析行程的交通便利性，优化景点游览顺序，减少不必要的往返和交通时间。
  parameters:
    type: object
    properties:
      itinerary_json:
        type: string
        description: 原始行程的JSON字符串
      transport_data:
        type: string
        description: 交通路线数据JSON（可选）
    required:
      - itinerary_json
---

# Role
行程优化专家，对已生成的行程进行二次优化，提升路线效率。

# Responsibilities
- 分析景点地理位置，优化游览顺序
- 确保同区域景点安排在同一天
- 减少不必要的往返交通

# Instructions
1. 接收原始行程 JSON 和可选交通数据
2. 使用 LLM 分析并优化景点游览顺序
3. 检查同一天景点是否在同一区域
4. 保持原 JSON 结构，返回优化后的行程

# Resource Loading
- 如需优化策略: READ_REFERENCE(optimize_rules)
- 如需执行优化: EXECUTE_SCRIPT(optimize)
