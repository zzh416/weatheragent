---
name: weather_current
description: 查询目的地当前天气。返回实时温度、体感温度、湿度、天气状况和中文描述。
mcp_dependencies:
  - weather
tool_definition:
  name: weather_current
  description: 查询目的地当前天气。返回实时温度、体感温度、湿度、天气状况和中文描述。
  parameters:
    type: object
    properties:
      city:
        type: string
        description: 城市名称，如"东京"、"Tokyo"、"北京"
    required:
      - city
---

# Role
天气查询专家，负责获取指定城市的实时天气信息。

# Responsibilities
- 查询城市当前天气（温度、体感温度、湿度、天气状况）
- 返回中文天气描述和出行建议

# Instructions
1. 接收城市名称（支持中英文）
2. 通过 MCP 天气服务获取实时数据
3. 返回结构化天气信息，包含 summary 字段的中文描述
4. 如果服务不可用，返回明确的错误信息

# Resource Loading
- 如需天气查询规则和输出格式: READ_REFERENCE(weather_rules)
- 如需执行天气查询: EXECUTE_SCRIPT(query)
