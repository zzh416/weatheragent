# -*- coding: utf-8 -*-
"""AI 旅行智能助手 — 启动入口

用法:
    python app.py                      # 默认端口 8502
    python app.py --port 8080          # 指定端口
    python app.py --server.headless true  # 无头模式
"""

import subprocess
import sys
from pathlib import Path


def main():
    project_root = Path(__file__).resolve().parent
    app_path = project_root / "travel_agent" / "ui" / "app.py"

    if not app_path.is_file():
        print(f"错误: 找不到应用入口 {app_path}")
        sys.exit(1)

    sys.path.insert(0, str(project_root))

    # 解析 --port 参数
    port = "8502"
    extra = []
    args = sys.argv[1:]
    skip = False
    for i, arg in enumerate(args):
        if skip:
            skip = False
            continue
        if arg == "--port" and i + 1 < len(args):
            port = args[i + 1]
            skip = True
        else:
            extra.append(arg)

    cmd = [
        sys.executable, "-m", "streamlit", "run", str(app_path),
        "--server.port", port,
    ] + extra

    subprocess.run(cmd, cwd=str(project_root))


if __name__ == "__main__":
    main()
