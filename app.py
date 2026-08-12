# -*- coding: utf-8 -*-
"""AI 旅行智能助手 — 启动入口 (FastAPI + SSE)

用法:
    python app.py                      # 默认端口 8502
    python app.py --port 8080          # 指定端口
"""

import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

# 解析 --port
port = "8502"
args = sys.argv[1:]
for i, arg in enumerate(args):
    if arg == "--port" and i + 1 < len(args):
        port = args[i + 1]
        break

import uvicorn
from travel_agent.api.server import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(port), log_level="info")
