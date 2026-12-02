---
name: weather_forecast
description: 通过高德查询目的地多日天气预报，返回服务覆盖的日期、天气和温度。
mcp_dependencies:
  - amap
tool_definition:
  name: weather_forecast
  description: 通过高德查询目的地多日天气预报，返回服务覆盖的日期、天气和温度。
  parameters:
    type: object
    properties:
      city:
        type: string
        description: 城市名称，如"东京"、"Tokyo"
      days:
        type: integer
        description: 兼容旧调用的预报天数参数，实际预报范围由高德提供
        default: 5
    required:
      - city
---

# Role
天气预报专家，负责查询目的地未来多天的天气情况，辅助行程规划和出行决策。

# Responsibilities
- 查询未来多日天气预报
- 提供高德返回的白天与夜间天气、温度数据

# Instructions
1. 接收城市名称
2. 通过高德 MCP 的 `maps_weather` 查询天气
3. 返回高德覆盖日期的预报，查询失败时返回结构化错误

# Resource Loading
- 如需预报规则和出行建议: READ_REFERENCE(forecast_rules)
- 如需执行预报查询: EXECUTE_SCRIPT(query)
