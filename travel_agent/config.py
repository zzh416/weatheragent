# travel_agent/config.py
# 全局配置 — API Keys & 参数

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载项目根目录的 .env 文件
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

# ============================================================
# LLM 配置 (通义千问 via DashScope)
# ============================================================
LLM_API_KEY = os.getenv("DASHSCOPE_API_KEY", "your-dashscope-api-key")
LLM_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
LLM_MODEL = "qwen-plus"

# ============================================================
# 天气 API (OpenWeatherMap)
# ============================================================
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
OPENWEATHER_BASE_URL = "https://api.openweathermap.org/data/2.5"

# ============================================================
# SerpAPI (Google Hotels / Flights)
# ============================================================
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY", "")

# ============================================================
# 汇率 API
# ============================================================
EXCHANGE_API_URL = "https://api.exchangerate-api.com/v4/latest"

# ============================================================
# 高德地图 (外部 MCP)
# ============================================================
AMAP_API_KEY = os.getenv("AMAP_API_KEY", "")

# ============================================================
# Agent 参数
# ============================================================
MAX_PARALLEL_AGENTS = 5
MCP_TIMEOUT = 30          # MCP 工具调用超时（秒）
BUDGET_CURRENCY = "CNY"
TEMPERATURE_EXTRACT = 0.3  # 参数提取用低温度
TEMPERATURE_GENERATE = 0.5  # 行程生成用中温度

# ============================================================
# Coordinator / Evaluator 参数
# ============================================================
EVALUATION_THRESHOLD = 70   # 评估通过的最低分数
MAX_REFINE_ROUNDS = 2       # 不达标时最多精炼轮数

# ============================================================
# 路径
# ============================================================
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(os.path.dirname(PROJECT_ROOT), "logs")
