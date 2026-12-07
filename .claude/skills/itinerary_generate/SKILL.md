---
name: itinerary_generate
runtime:
  result_key: days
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
      origin:
        type: string
        description: 出发地
      dates:
        type: string
        description: 旅行日期范围 YYYY-MM-DD~YYYY-MM-DD
      trip_days:
        type: array
        description: 本次生成涉及的确切日期及各日规划条件
        items:
          type: object
          properties:
            date:
              type: string
            day_of_week:
              type: string
            weather_summary:
              type: string
            zone_hint:
              type: string
          required:
            - date
      weather_data:
        type: string
        description: 未提供逐日条件时使用的已核实天气
      attractions:
        type: string
        description: 景点数据JSON
      hotel:
        type: string
        description: 酒店信息JSON
      hotel_anchor:
        type: string
        description: 用于安排路线的住宿参考区域
      interests:
        type: string
        description: 兴趣标签，如"动漫、美食"
      notes:
        type: string
        description: 用户的出行偏好
      budget_info:
        type: string
        description: 预算和人数信息JSON
      guide_context:
        type: string
        description: 待核实的攻略和出行建议
      previous_days:
        type: string
        description: 已安排且应避免重复的游览景点
      single_day:
        type: boolean
        description: 仅生成一个指定日期的行程
      zone_hint:
        type: string
        description: 未提供逐日条件时使用的区域建议
      day_of_week:
        type: string
        description: 未提供逐日条件时使用的星期
    required:
      - destination
      - dates
---

# Role
旅行行程规划师，综合所有信息生成详细的每日行程安排。

# Responsibilities
- 根据天气、景点、住宿参考区域和交通信息生成每日行程
- 遵循五大生成原则：考虑天气、地理优化、节奏合理、体力分配、兴趣优先
- 每天分为上午、中午、下午、晚上四个时段

# Instructions
1. 接收目的地、日期、天气、景点、可选的住宿参考区域、兴趣和预算信息
2. 使用一次 LLM 请求生成输入日期的全部行程。修复个别日期时仅生成目标日期
3. 每个时段安排一项简短活动，按景点距离和体力调整节奏
4. 根据对应日期的已核实天气选择室内或室外活动，缺少预报时保留灵活安排。天气由后端单独展示
5. 返回结构化的逐日行程，每个输入日期出现一次，可附简短概览和贴士
6. 后端统一选酒店，并插入入住、续住和退房。生成内容聚焦抵达、游览和返程，交通说明只描述已安排的地点之间的移动

# Resource Loading
- 如需行程生成原则: READ_REFERENCE(planning_principles)
- 如需每日模板: READ_REFERENCE(daily_template)
- 如需执行生成: EXECUTE_SCRIPT(generate)
