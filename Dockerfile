FROM python:3.11-slim

# 安装 PostgreSQL 客户端开发库和依赖构建工具
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装依赖（利用 Docker 缓存层）
COPY travel_agent/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt uv

# 复制项目文件
COPY app.py .
COPY travel_agent/ ./travel_agent/
COPY static/ ./static/
COPY .claude/skills/ ./.claude/skills/

# 端口
EXPOSE 8502

# 启动命令
CMD ["python", "app.py"]
