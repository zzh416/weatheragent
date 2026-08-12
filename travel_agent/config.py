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
# SerpAPI (Google Hotels)
# ============================================================
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY", "")

# ============================================================
# 高德地图 (外部 MCP)
# ============================================================
AMAP_API_KEY = os.getenv("AMAP_API_KEY", "")

# ============================================================
# 数据库 (PostgreSQL 主存储 / SQLite 降级)
# ============================================================
# DATABASE_URL 如: postgresql://user:pass@localhost:5432/travel_agent
DATABASE_URL = os.getenv("DATABASE_URL", "")

# Redis 缓存 (可选，不可用时自动降级)
# REDIS_URL 如: redis://localhost:6379/0
REDIS_URL = os.getenv("REDIS_URL", "")

# ============================================================
# 路径
# ============================================================
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(os.path.dirname(PROJECT_ROOT), "logs")
