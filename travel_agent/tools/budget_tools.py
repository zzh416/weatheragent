# travel_agent/tools/budget_tools.py
"""预算相关 Tool"""

from .base import BaseTool


class BudgetCalculateTool(BaseTool):
    name = "budget_calculate"
    description = "计算旅行各项费用汇总"
    mcp_server = "budget"
    mcp_tool_name = "calculate_budget"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "flight_cost": {"type": "number", "description": "机票费用"},
                        "hotel_cost": {"type": "number", "description": "酒店总费用"},
                        "days": {"type": "integer", "description": "旅行天数"},
                        "travelers": {"type": "integer", "description": "出行人数"},
                        "destination": {"type": "string", "description": "目的地"}
                    },
                    "required": ["flight_cost", "hotel_cost", "days"]
                }
            }
        }


class ExchangeRateTool(BaseTool):
    name = "exchange_rate"
    description = "查询实时汇率"
    mcp_server = "budget"
    mcp_tool_name = "get_exchange_rate"

    def to_tool_def(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "base_currency": {
                            "type": "string",
                            "description": "基准货币代码，如 CNY"
                        },
                        "target_currency": {
                            "type": "string",
                            "description": "目标货币代码，如 JPY"
                        }
                    },
                    "required": ["base_currency", "target_currency"]
                }
            }
        }


class BudgetTemplateTool(BaseTool):
    name = "budget_template"
    description = "获取特定目的地的预算模板（每日餐饮/交通/门票估算）"
    mcp_server = "budget"
    mcp_tool_name = "get_budget_template"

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
                        "style": {
                            "type": "string",
                            "enum": ["budget", "comfort", "luxury"],
                            "description": "旅行风格"
                        }
                    },
                    "required": ["destination"]
                }
            }
        }
