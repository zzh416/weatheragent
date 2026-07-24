# travel_agent/tools/hotel_tools.py
"""酒店相关 Tool"""

from .base import BaseTool


class HotelSearchTool(BaseTool):
    name = "hotel_search"
    description = "搜索目的地酒店，返回酒店列表（名称、价格、评分、位置）"
    mcp_server = "hotel"
    mcp_tool_name = "search_hotels"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "destination": {
                            "type": "string",
                            "description": "目的地城市"
                        },
                        "check_in": {
                            "type": "string",
                            "description": "入住日期 YYYY-MM-DD"
                        },
                        "check_out": {
                            "type": "string",
                            "description": "退房日期 YYYY-MM-DD"
                        },
                        "adults": {
                            "type": "integer",
                            "description": "成人数量，默认 1"
                        }
                    },
                    "required": ["destination"]
                }
            }
        }


class HotelFilterTool(BaseTool):
    name = "hotel_filter"
    description = "根据价格、位置等条件筛选酒店"
    mcp_server = "hotel"
    mcp_tool_name = "filter_hotels"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "hotels_data": {
                            "type": "string",
                            "description": "酒店搜索结果的 JSON 字符串"
                        },
                        "max_price": {
                            "type": "number",
                            "description": "最高价格（每晚）"
                        },
                        "location_keyword": {
                            "type": "string",
                            "description": "位置关键词筛选"
                        },
                        "min_rating": {
                            "type": "number",
                            "description": "最低评分"
                        }
                    },
                    "required": ["hotels_data"]
                }
            }
        }
