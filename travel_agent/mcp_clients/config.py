# travel_agent/mcp_clients/config.py
"""MCP Server 连接配置"""

import os
import sys
import shutil

# 项目根路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 从 travel_agent.config 读取 API Keys（含默认值）
from ..config import SERPAPI_API_KEY, AMAP_API_KEY


def _check_prerequisites() -> dict:
    """预检：判断各 MCP Server 是否具备运行条件"""
    results = {}

    # 检查 npx/uvx
    has_uvx = shutil.which("uvx") is not None

    # API Keys
    has_serpapi = bool(SERPAPI_API_KEY) and "your-" not in str(SERPAPI_API_KEY)
    has_amap = bool(AMAP_API_KEY) and "your-" not in str(AMAP_API_KEY)

    # 检查 Python server 脚本
    hotel_ok = os.path.isfile(os.path.join(PROJECT_ROOT, "mcp_servers", "hotel_server.py"))

    results["hotel"] = hotel_ok and has_serpapi
    results["amap"] = has_uvx and has_amap

    return results


# 预检结果
_SERVER_READY = _check_prerequisites()

# ============================================================
# MCP Server 配置
# ============================================================

MCP_SERVER_CONFIGS = {
    "hotel": {
        "command": sys.executable,
        "args": [os.path.join(PROJECT_ROOT, "mcp_servers", "hotel_server.py")],
        "env": {"SERPAPI_API_KEY": SERPAPI_API_KEY},
        "enabled": _SERVER_READY["hotel"],
        "description": "酒店搜索 (SerpAPI)",
    },
    "amap": {
        "command": "uvx",
        "args": ["amap-mcp-server"],
        "env": {"AMAP_MAPS_API_KEY": AMAP_API_KEY},
        "enabled": _SERVER_READY["amap"],
        "description": "高德地图 (天气/POI/路线)",
    },
}

# Agent → MCP 依赖映射
AGENT_MCP_MAP = {
    "weather": ["amap"],
    "attraction": ["amap"],
    "hotel": ["hotel"],
    "planner": [],
}
