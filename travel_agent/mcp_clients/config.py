# travel_agent/mcp_clients/config.py
"""MCP Server 连接配置"""

import os
import sys
import shutil

# 项目根路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 从 travel_agent.config 读取 API Keys（含默认值）
from ..config import OPENWEATHER_API_KEY, SERPAPI_API_KEY, AMAP_API_KEY


def _check_prerequisites() -> dict:
    """预检：判断各 MCP Server 是否具备运行条件"""
    results = {}

    # 检查 npx/uvx
    has_uvx = shutil.which("uvx") is not None

    # API Keys（使用 config 模块的值，已含默认值）
    has_openweather = bool(OPENWEATHER_API_KEY) and "your-" not in str(OPENWEATHER_API_KEY)
    has_serpapi = bool(SERPAPI_API_KEY) and "your-" not in str(SERPAPI_API_KEY)
    has_amap = bool(AMAP_API_KEY) and "your-" not in str(AMAP_API_KEY)

    # 检查自建 Python server 脚本是否存在
    py_servers = ["weather_server.py", "hotel_server.py", "flight_server.py", "budget_server.py"]
    py_server_ok = all(
        os.path.isfile(os.path.join(PROJECT_ROOT, "mcp_servers", script))
        for script in py_servers
    )

    results["weather"] = py_server_ok and has_openweather
    results["hotel"] = py_server_ok and has_serpapi
    results["flight"] = py_server_ok and has_serpapi
    results["budget"] = py_server_ok
    results["amap"] = has_uvx and has_amap
    results["web_search"] = has_uvx

    return results


# 预检结果
_SERVER_READY = _check_prerequisites()

# ============================================================
# MCP Server 配置
# ============================================================

MCP_SERVER_CONFIGS = {
    "weather": {
        "command": sys.executable,
        "args": [os.path.join(PROJECT_ROOT, "mcp_servers", "weather_server.py")],
        "env": {"OPENWEATHER_API_KEY": OPENWEATHER_API_KEY},
        "enabled": _SERVER_READY["weather"],
        "description": "天气查询 (OpenWeatherMap)",
    },
    "hotel": {
        "command": sys.executable,
        "args": [os.path.join(PROJECT_ROOT, "mcp_servers", "hotel_server.py")],
        "env": {"SERPAPI_API_KEY": SERPAPI_API_KEY},
        "enabled": _SERVER_READY["hotel"],
        "description": "酒店搜索 (SerpAPI Google Hotels)",
    },
    "flight": {
        "command": sys.executable,
        "args": [os.path.join(PROJECT_ROOT, "mcp_servers", "flight_server.py")],
        "env": {"SERPAPI_API_KEY": SERPAPI_API_KEY},
        "enabled": _SERVER_READY["flight"],
        "description": "航班搜索 (SerpAPI Google Flights)",
    },
    "budget": {
        "command": sys.executable,
        "args": [os.path.join(PROJECT_ROOT, "mcp_servers", "budget_server.py")],
        "env": {},
        "enabled": _SERVER_READY["budget"],
        "description": "汇率 + 预算模板",
    },
    "amap": {
        "command": "uvx",
        "args": ["amap-mcp-server"],
        "env": {"AMAP_MAPS_API_KEY": AMAP_API_KEY},
        "enabled": _SERVER_READY["amap"],
        "description": "高德地图",
    },
    "web_search": {
        "command": "uvx",
        "args": ["duckduckgo-mcp-server"],
        "env": {},
        "enabled": _SERVER_READY["web_search"],
        "description": "联网搜索 (DuckDuckGo)",
    },
}

# Agent → MCP 依赖映射
AGENT_MCP_MAP = {
    "weather": ["weather"],
    "attraction": ["amap"],
    "hotel": ["hotel"],
    "traffic": ["flight", "amap"],
    "route": ["flight", "amap"],
    "search": ["web_search"],
    "budget": ["budget"],
    "schedule": [],
    "recommendation": ["web_search"],
    "evaluator": [],
    "planner": [],
    "coordinator": [],
}
