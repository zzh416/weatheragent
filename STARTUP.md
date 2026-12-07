# 本地启动指南

## 首次配置

在项目根目录打开 Windows PowerShell。本地 Python 启动需要 Python 3.10 或更新版本，以及可用的 PostgreSQL。使用 Compose 数据库时，先安装并打开 Docker Desktop。如果还没有 `.env`，从模板创建一份。

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

在根目录下的 `.env` 中填写需要的配置。

| 配置项 | 用途 |
| --- | --- |
| `DASHSCOPE_API_KEY` | 通义千问 API 密钥，生成旅行行程和攻略时需要。 |
| `AMAP_API_KEY` | 高德 API 密钥，用于景点、路线、酒店行政区核实和部分国内天气查询的地名定位。 |
| `SERPAPI_API_KEY` | 可选，用于查询酒店信息。 |
| `DATABASE_URL` | 连接自备 PostgreSQL 时设置。留空时，`start.ps1` 和 Docker Compose 会为应用使用 Compose 的本地 PostgreSQL。直接运行 `python app.py` 时需要提供连接地址。 |
| `POSTGRES_HOST_PORT` | 本地 Compose 数据库发布到 `127.0.0.1` 的端口，默认为 `55433`。 |
| `JWT_SECRET` | 可选，配置固定的会话签名密钥，便于在服务重启后继续使用现有登录会话。 |

行程天气使用 Open-Meteo 的非商用接口，默认查询目的地当地当天起 10 天，无需填写天气 API 密钥。 [Open-Meteo 使用条款](https://open-meteo.com/en/terms)

## 启动和停止

```powershell
.\start.ps1
```

看到 Uvicorn 启动信息后，打开[旅行规划页面](http://127.0.0.1:8502/)。登录或注册后，即可提交旅行规划。在运行脚本的终端按 `Ctrl+C` 停止服务。

脚本会复用可用的 `.venv`，首次启动时自动创建虚拟环境。如果已有 `.venv` 中的 Python 路径失效，脚本会在 `.venv-start` 中准备独立环境。初次使用、依赖清单变化或缺少 `uvx` 时会自动安装所需依赖。未配置 `DATABASE_URL` 时，脚本会等待 Compose 的 PostgreSQL 健康检查通过，再启动应用。按 `Ctrl+C` 后，如需关闭本地数据库，可运行 `docker compose stop db`。

## Docker Compose 启动完整服务

```powershell
docker compose up -d --build
```

打开[旅行规划页面](http://127.0.0.1:8502/)。应用容器默认通过 `db:5432` 连接 PostgreSQL，数据保存在 `pgdata` 卷中。`docker compose stop` 停止服务并保留数据卷。使用外部 PostgreSQL 时，设置容器可访问的 `DATABASE_URL`，再运行 `docker compose up -d --build --no-deps web`。

## 日志文件

应用日志默认追加到项目的 `logs/`。目录按访问请求 `access`、服务与任务 `api`、`agent`、`llm`、`skill`、`mcp`、数据存储 `storage` 和应用通用事件 `app` 分类。错误事件同时汇集到 `errors`。每个进程按 UTC 日期写入独立的 UTF-8 `.jsonl` 文件，行程相关日志可用 `task_id` 串联。

本地运行可通过 `.env` 中的 `TRAVEL_LOG_DIR` 改用其他目录。Docker Compose 将容器的 `/app/logs` 挂载到项目的 `logs/`，容器重新创建后仍可从宿主机读取已有文件。访问日志记录路径、方法和响应状态。Agent 和模型日志记录事件摘要，详细的模型消息和工具载荷仍从运行时控制台查看。

## 迁移旧版 SQLite 账号和偏好

停止旧应用并备份原 SQLite 数据库。启动目标 PostgreSQL 并设置 `DATABASE_URL`。如果使用默认 Compose 数据库，在项目根目录运行以下命令，并根据实际情况替换端口或源文件路径。

```powershell
docker compose up -d --wait db
$env:DATABASE_URL = 'postgresql://travel:travel123@127.0.0.1:55433/travel_agent'
python -m scripts.migrate_sqlite_to_postgres --source 'travel_agent/memory/user_profiles.db'
```

迁移命令需要在已安装项目依赖的 Python 环境中运行。确认迁移成功后，再用新服务登录原有账户并验证旅行偏好。

## 常见问题

- **端口已占用**。使用 `.\start.ps1 -Port 8503`，再打开[备用端口](http://127.0.0.1:8503/)。
- **PostgreSQL 启动失败**。检查 Docker Desktop 是否正在运行。若 `55433` 已被占用，可在 `.env` 中将 `POSTGRES_HOST_PORT` 设置为另一个空闲端口。使用自备数据库时，确认连接地址、数据库和用户权限。
- **找不到兼容的 Python**。创建虚拟环境时可显式指定解释器，例如 `.\start.ps1 -PythonPath 'C:\Python313\python.exe'`。
- **依赖安装失败**。确认当前网络可访问配置的 Python 包镜像，再运行启动脚本。
- **能打开页面但规划失败或数据缺失**。检查 `.env` 中对应的模型、天气或酒店服务密钥，再重启服务。
