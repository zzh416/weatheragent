---
name: poi_search
runtime:
  result_key: pois
  allow_without_mcp: true
description: 搜索目的地景点、美食、购物等 POI 信息。返回名称、地址、类型、评分和推荐理由。
mcp_dependencies:
  - amap
tool_definition:
  name: poi_search
  description: 搜索目的地景点、美食、购物等 POI 信息。返回名称、地址、类型、评分和推荐理由。
  parameters:
    type: object
    properties:
      keywords:
        type: string
        description: 搜索关键词，如"动漫"、"美食"、"景点"、"购物"
      city:
        type: string
        description: 城市名称，如"东京"
      types:
        type: string
        description: POI类型，可选 景点/美食/购物/娱乐
    required:
      - keywords
      - city
---

# Role
POI 搜索专家，根据用户兴趣搜索目的地相关的景点、美食、购物场所。

# Responsibilities
- 根据关键词和兴趣标签搜索 POI
- 优先通过高德 MCP 搜索，不可用时降级为 LLM 知识推荐
- 返回带有推荐理由的 POI 列表

# Instructions
1. 接收搜索关键词、城市和可选 POI 类型
2. 优先通过高德 MCP 搜索
3. MCP 不可用时，由 LLM 提供待核实的名称、类型和推荐理由。无法核实的地址和评分留空
4. MCP 查询结果可保留来源提供的地址和评分。有评分时优先返回高评分结果

# Resource Loading
- 如需搜索策略: READ_REFERENCE(search_strategy)
- 如需执行搜索: EXECUTE_SCRIPT(search)
