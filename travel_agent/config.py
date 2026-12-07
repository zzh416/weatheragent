# travel_agent/config.py
# 全局配置 — API Keys & 参数

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载项目根目录的 .env 文件
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")
JWT_SECRET = os.getenv("JWT_SECRET", "")

# ============================================================
# LLM 配置 (通义千问 via DashScope)
# ============================================================
LLM_API_KEY = os.getenv("DASHSCOPE_API_KEY", "your-dashscope-api-key")
LLM_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
LLM_MODEL = "qwen-plus"

# 行程天气预报窗口，包含目的地当地当天。
WEATHER_FORECAST_DAYS = 10

# ============================================================
# SerpAPI (Google Hotels)
# ============================================================
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY", "")

# ============================================================
# 高德地图 (外部 MCP)
# ============================================================
AMAP_API_KEY = os.getenv("AMAP_API_KEY", "")

# ============================================================
# 数据库 (PostgreSQL)
# ============================================================
# DATABASE_URL 如: postgresql://user:pass@localhost:5432/travel_agent
DATABASE_URL = os.getenv("DATABASE_URL", "")
