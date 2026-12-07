"""Append application events to category-specific UTF-8 JSON Lines files."""

import json
import logging
import os
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock


task_log_id: ContextVar[str | None] = ContextVar("task_log_id", default=None)
_config_lock = Lock()
_project_root = Path(__file__).resolve().parents[2]
_categories = (
    ("access", ("uvicorn.access",)),
    ("api", ("uvicorn", "travel_agent.api")),
    ("agent", ("travel_agent.agents", "travel_agent.events.agent")),
    ("llm", ("travel_agent.llm", "travel_agent.events.llm")),
    ("skill", ("skill", "travel_agent.skills", "travel_agent.events.skill")),
    ("mcp", ("mcp", "travel_agent.mcp_clients", "travel_agent.mcp_servers")),
    ("storage", ("travel_agent.memory",)),
    ("app", ("travel_agent",)),
)


class CategoryFileHandler(logging.Handler):
    """Use one append-only file per UTC day, category and worker process."""

    def __init__(self, directory: Path):
        super().__init__(logging.INFO)
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def emit(self, record: logging.LogRecord) -> None:
        category = next((category for category, prefixes in _categories
                         if any(record.name == prefix or record.name.startswith(f"{prefix}.") for prefix in prefixes)), None)
        if category is None:
            return

        timestamp = datetime.fromtimestamp(record.created, timezone.utc)
        event = {
            "timestamp": timestamp.isoformat(timespec="milliseconds"),
            "category": category,
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.levelname.lower()),
        }
        if task_id := task_log_id.get():
            event["task_id"] = task_id
        if category == "access" and isinstance(record.args, tuple) and len(record.args) == 5:
            _, method, path, _, status = record.args
            event.update(event="http_request", method=method, path=path.split("?", 1)[0], status=status)
        else:
            event["message"] = record.getMessage()
        if elapsed := getattr(record, "elapsed", None):
            event["elapsed"] = elapsed
        if record.exc_info and record.exc_info[0]:
            event["exception"] = record.exc_info[0].__name__

        try:
            line = json.dumps(event, ensure_ascii=False) + "\n"
            for folder in (category, "errors") if record.levelno >= logging.ERROR else (category,):
                directory = self.directory / folder
                directory.mkdir(exist_ok=True)
                with (directory / f"{timestamp:%Y-%m-%d}-{os.getpid()}.jsonl").open("a", encoding="utf-8") as log:
                    log.write(line)
        except (OSError, TypeError, ValueError):
            self.handleError(record)


def configure_file_logging() -> None:
    """Enable persistence for FastAPI and Uvicorn without replacing console handlers."""
    directory = Path(os.environ.get("TRAVEL_LOG_DIR", "logs") or "logs").expanduser()
    directory = (_project_root / directory).resolve()
    root = logging.getLogger()
    with _config_lock:
        handler = next((item for item in root.handlers if isinstance(item, CategoryFileHandler)), None)
        if handler is None:
            handler = CategoryFileHandler(directory)
            root.addHandler(handler)
        for name in ("travel_agent", "skill"):
            logging.getLogger(name).setLevel(logging.INFO)
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "travel_agent.events"):
            logger = logging.getLogger(name)
            if not logger.propagate and handler not in logger.handlers:
                logger.addHandler(handler)
