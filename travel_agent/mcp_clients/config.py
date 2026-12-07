# travel_agent/mcp_clients/config.py
"""MCP Server 连接配置"""

import os
import sys
import shutil

# 项目根路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 从 travel_agent.config 读取 API Keys（含默认值）
from ..config import AMAP_API_KEY, SERPAPI_API_KEY


def _check_prerequisites() -> dict:
    """预检：判断各 MCP Server 是否具备运行条件"""
    results = {}

    # 检查 uvx
    has_uvx = shutil.which("uvx") is not None

    # API Keys
    has_serpapi = bool(SERPAPI_API_KEY) and "your-" not in str(SERPAPI_API_KEY)
    has_amap = bool(AMAP_API_KEY) and "your-" not in str(AMAP_API_KEY)

    # 检查 Python server 脚本
    weather_ok = os.path.isfile(os.path.join(PROJECT_ROOT, "mcp_servers", "weather_server.py"))
    hotel_ok = os.path.isfile(os.path.join(PROJECT_ROOT, "mcp_servers", "hotel_server.py"))

    results["weather"] = weather_ok
    results["hotel"] = hotel_ok and has_serpapi
    results["amap"] = has_uvx and has_amap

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
        "enabled": _SERVER_READY["weather"],
        "description": "天气预报 (Open-Meteo)",
    },
    "hotel": {
        "command": sys.executable,
        "args": [os.path.join(PROJECT_ROOT, "mcp_servers", "hotel_server.py")],
        "env": {"SERPAPI_API_KEY": SERPAPI_API_KEY},
        "enabled": _SERVER_READY["hotel"],
        "description": "酒店搜索 (SerpAPI)",
    },
    "amap": {
        "command": "uvx",
        # 高德工具的 MCP 依赖使用 Pydantic 2.12 前的类型解析接口。
        "args": ["--python", sys.executable, "--with", "pydantic<2.12", "amap-mcp-server"],
        "env": {"AMAP_MAPS_API_KEY": AMAP_API_KEY},
        "enabled": _SERVER_READY["amap"],
        "description": "高德地图 (天气/POI/路线)",
    },
}
