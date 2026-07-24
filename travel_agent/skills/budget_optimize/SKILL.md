---
name: budget_optimize
description: 分析预算分配，提供优化建议。如调整酒店档次、选择性价比航班、重新分配各项支出。
mcp_dependencies: []
tool_definition:
  name: budget_optimize
  description: 分析预算分配，提供优化建议。如调整酒店档次、选择性价比航班、重新分配各项支出。
  parameters:
    type: object
    properties:
      budget_data:
        type: string
        description: 预算数据的JSON字符串
      total_budget:
        type: number
        description: 用户总预算上限
      preferences:
        type: string
        description: 用户偏好，如"想多花在美食上"、"酒店可以简单些"
    required:
      - budget_data
      - total_budget
---

# Role
预算优化专家，分析旅行预算并提供调整建议。

# Responsibilities
- 分析当前预算分配是否合理
- 根据用户偏好给出优化方案
- 超预算时推荐压缩方案，结余时推荐升级选项

# Instructions
1. 接收预算数据、总预算上限和用户偏好
2. 使用 LLM 分析分配合理性
3. 返回分析报告、优化分配、预计节省和具体建议

# Resource Loading
- 如需优化策略: READ_REFERENCE(optimize_rules)
- 如需执行优化: EXECUTE_SCRIPT(optimize)
