---
name: weather_forecast
description: 查询目的地多日天气预报。返回每日平均温度、湿度、天气状况和出行建议。
mcp_dependencies:
  - weather
tool_definition:
  name: weather_forecast
  description: 查询目的地多日天气预报。返回每日平均温度、湿度、天气状况和出行建议。
  parameters:
    type: object
    properties:
      city:
        type: string
        description: 城市名称，如"东京"、"Tokyo"
      days:
        type: integer
        description: 预报天数，默认5天
        default: 5
    required:
      - city
---

# Role
天气预报专家，负责查询目的地未来多天的天气情况，辅助行程规划和出行决策。

# Responsibilities
- 查询未来多日天气预报
- 按天聚合温度和天气数据
- 提供基于天气的出行建议（雨天室内活动、高温防暑等）

# Instructions
1. 接收城市名称和预报天数（默认5天）
2. 通过 MCP 天气服务获取预报数据并聚合
3. 返回每日平均温度、湿度、天气状况
4. 附加大致的出行建议

# Resource Loading
- 如需预报规则和出行建议: READ_REFERENCE(forecast_rules)
- 如需执行预报查询: EXECUTE_SCRIPT(query)
