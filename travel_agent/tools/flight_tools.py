# travel_agent/tools/flight_tools.py
"""航班相关 Tool"""

from .base import BaseTool


class FlightSearchTool(BaseTool):
    name = "flight_search"
    description = "搜索航班信息，返回航班列表（航空公司、时间、价格、经停）"
    mcp_server = "flight"
    mcp_tool_name = "search_flights"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "departure": {
                            "type": "string",
                            "description": "出发城市，如 北京、上海"
                        },
                        "arrival": {
                            "type": "string",
                            "description": "到达城市"
                        },
                        "outbound_date": {
                            "type": "string",
                            "description": "出发日期 YYYY-MM-DD"
                        },
                        "return_date": {
                            "type": "string",
                            "description": "返程日期 YYYY-MM-DD（可选）"
                        }
                    },
                    "required": ["departure", "arrival", "outbound_date"]
                }
            }
        }
