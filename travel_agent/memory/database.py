"""账户、偏好和技能缓存共享的 PostgreSQL 引擎。"""

from threading import Lock

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import ArgumentError

from .. import config

_engines: dict[URL, Engine] = {}
_engine_lock = Lock()


def get_database_engine(database_url: str | None = None) -> Engine:
    """为指定的 PostgreSQL URL 复用连接池，首次使用时才建立连接。"""
    raw_url = config.DATABASE_URL if database_url is None else database_url
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise ValueError("请设置 DATABASE_URL，指定 PostgreSQL 数据库。")

    try:
        url = make_url(raw_url.strip())
    except (ArgumentError, ValueError):
        raise ValueError("DATABASE_URL 不是有效的 PostgreSQL 连接 URL。") from None

    if url.drivername not in ("postgresql", "postgresql+psycopg2") or not url.database:
        raise ValueError("DATABASE_URL 必须使用 postgresql:// 或 postgresql+psycopg2://，并指定数据库名。")
    if url.port is not None and not 1 <= url.port <= 65535:
        raise ValueError("DATABASE_URL 的端口必须在 1 到 65535 之间。")

    url = url.set(drivername="postgresql+psycopg2")
    with _engine_lock:
        engine = _engines.get(url)
        if engine is None:
            engine = create_engine(
                url, pool_size=5, max_overflow=10, pool_pre_ping=True, pool_recycle=3600,
            )
            _engines[url] = engine
    return engine
