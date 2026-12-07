---
name: weather_forecast
runtime:
  result_key: forecasts
  allow_without_mcp: true
description: 通过 Open-Meteo 查询目的地多日预报，默认 10 天，返回有数据的日期、天气和温度。
mcp_dependencies:
  - weather
tool_definition:
  name: weather_forecast
  description: 通过 Open-Meteo 查询目的地多日预报，默认 10 天，返回有数据的日期、天气和温度。
  parameters:
    type: object
    properties:
      city:
        type: string
        description: 城市名称，如"东京"、"Tokyo"
      days:
        type: integer
        description: 从目的地当地当天起查询的预报天数
        default: 10
        minimum: 1
        maximum: 16
    required:
      - city
---

# Role
天气预报专家，负责查询目的地未来多天的天气情况，辅助行程规划和出行决策。

# Responsibilities
- 查询未来多日天气预报
- 按目的地当地日期提供天气和预报时段内的最高、最低气温

# Instructions
1. 接收城市名称
2. 通过天气 MCP 的 `get_weather_forecast` 查询 Open-Meteo
3. 返回接口覆盖日期的预报，查询失败时返回结构化错误

# Resource Loading
- 如需预报规则和出行建议: READ_REFERENCE(forecast_rules)
- 如需执行预报查询: EXECUTE_SCRIPT(query)
