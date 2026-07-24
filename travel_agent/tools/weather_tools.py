# travel_agent/tools/weather_tools.py
"""天气相关 Tool"""

from .base import BaseTool


class CurrentWeatherTool(BaseTool):
    name = "weather_current"
    description = "查询指定城市当前天气（温度、湿度、风速、天气状况）"
    mcp_server = "weather"
    mcp_tool_name = "get_current_weather"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {
                            "type": "string",
                            "description": "城市名称，如 Tokyo、北京、Paris"
                        },
                        "units": {
                            "type": "string",
                            "enum": ["metric", "imperial"],
                            "description": "温度单位，metric=摄氏度"
                        }
                    },
                    "required": ["city"]
                }
            }
        }


class WeatherForecastTool(BaseTool):
    name = "weather_forecast"
    description = "查询指定城市未来多日天气预报"
    mcp_server = "weather"
    mcp_tool_name = "get_weather_forecast"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {
                            "type": "string",
                            "description": "城市名称"
                        },
                        "days": {
                            "type": "integer",
                            "description": "预报天数，默认 7"
                        }
                    },
                    "required": ["city"]
                }
            }
        }
