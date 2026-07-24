# error_recovery/storage.py
"""存储抽象层 — 文件存储 + 预留 DB/Redis/Vector 接口"""

import os
import json
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional


# ============================================================
# 抽象基类
# ============================================================
class ErrorStorage(ABC):
    @abstractmethod
    def save(self, record: dict) -> str:
        """保存错误记录，返回 storage_id"""
        ...

    @abstractmethod
    def query(self, **filters) -> list[dict]:
        """查询错误记录"""
        ...


class TraceStorage(ABC):
    @abstractmethod
    def save(self, record: dict) -> str:
        """保存追踪记录"""
        ...

    @abstractmethod
    def load(self, trace_id: str) -> Optional[dict]:
        """加载追踪记录"""
        ...


# ============================================================
# 文件存储实现
# ============================================================
class FileErrorStorage(ErrorStorage):
    """错误记录 → logs/errors/{date}.jsonl"""

    def __init__(self, base_dir: str = None):
        if base_dir is None:
            base_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                "logs", "errors"
            )
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)

    def _daily_file(self) -> str:
        date_str = datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.base_dir, f"{date_str}.jsonl")

    def save(self, record: dict) -> str:
        filepath = self._daily_file()
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(line)
        return record.get("error_id", "")

    def query(self, **filters) -> list[dict]:
        """简单查询（全量扫描当日文件）"""
        filepath = self._daily_file()
        if not os.path.isfile(filepath):
            return []
        results = []
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line.strip())
                    match = True
                    for key, val in filters.items():
                        if record.get(key) != val:
                            match = False
                            break
                    if match:
                        results.append(record)
                except json.JSONDecodeError:
                    continue
        return results


class FileTraceStorage(TraceStorage):
    """追踪记录 → logs/traces/{trace_id}.json"""

    def __init__(self, base_dir: str = None):
        if base_dir is None:
            base_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                "logs", "traces"
            )
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)

    def save(self, record: dict) -> str:
        trace_id = record.get("trace_id", "unknown")
        filepath = os.path.join(self.base_dir, f"{trace_id}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        return trace_id

    def load(self, trace_id: str) -> Optional[dict]:
        filepath = os.path.join(self.base_dir, f"{trace_id}.json")
        if not os.path.isfile(filepath):
            return None
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)


# ============================================================
# 预留扩展接口
# ============================================================
class PostgresErrorStorage(ErrorStorage):
    """预留：PostgreSQL 存储"""
    def save(self, record: dict) -> str:
        raise NotImplementedError("PostgreSQL storage not implemented yet")

    def query(self, **filters) -> list[dict]:
        raise NotImplementedError("PostgreSQL storage not implemented yet")


class RedisErrorCache:
    """预留：Redis 缓存热点错误"""
    def __init__(self, redis_url: str = "redis://localhost:6379"):
        self.redis_url = redis_url

    def cache(self, key: str, value: dict, ttl: int = 3600):
        raise NotImplementedError("Redis cache not implemented yet")

    def get(self, key: str) -> Optional[dict]:
        raise NotImplementedError("Redis cache not implemented yet")


class VectorErrorStore:
    """预留：向量数据库（相似错误检索）"""
    def __init__(self, vector_db_url: str = ""):
        self.vector_db_url = vector_db_url

    def embed_and_store(self, error_record: dict):
        raise NotImplementedError("Vector store not implemented yet")

    def find_similar(self, error_message: str, top_k: int = 5) -> list[dict]:
        raise NotImplementedError("Vector store not implemented yet")
