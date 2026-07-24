---
name: itinerary_generate
description: 基于天气、景点、酒店、交通信息生成每日行程安排。包含时间段、活动、餐饮和交通方式。
mcp_dependencies: []
tool_definition:
  name: itinerary_generate
  description: 基于天气、景点、酒店、交通信息生成每日行程安排。包含时间段、活动、餐饮和交通方式。
  parameters:
    type: object
    properties:
      destination:
        type: string
        description: 目的地
      dates:
        type: string
        description: 旅行日期范围 YYYY-MM-DD~YYYY-MM-DD
      weather_data:
        type: string
        description: 天气数据JSON
      attractions:
        type: string
        description: 景点数据JSON
      hotel:
        type: string
        description: 酒店信息JSON
      interests:
        type: string
        description: 兴趣标签，如"动漫、美食"
      budget_info:
        type: string
        description: 预算信息JSON
    required:
      - destination
      - dates
---

# Role
旅行行程规划师，综合所有信息生成详细的每日行程安排。

# Responsibilities
- 根据天气、景点、酒店、交通等信息生成每日行程
- 遵循五大生成原则：考虑天气、地理优化、节奏合理、体力分配、兴趣优先
- 每天分为上午、中午、下午、晚上四个时段

# Instructions
1. 接收目的地、日期、天气、景点、酒店、兴趣和预算信息
2. 使用 LLM 按五大原则生成行程
3. 每天安排2-3个主要景点
4. 雨天安排室内活动，晴天安排户外
5. 返回结构化的逐日行程

# Resource Loading
- 如需行程生成原则: READ_REFERENCE(planning_principles)
- 如需每日模板: READ_REFERENCE(daily_template)
- 如需执行生成: EXECUTE_SCRIPT(generate)
