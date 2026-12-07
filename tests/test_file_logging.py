import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from travel_agent.utils.file_logging import CategoryFileHandler, task_log_id


class FileLoggingTests(TestCase):
    def test_component_and_error_files_preserve_task_context(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            handler = CategoryFileHandler(directory)
            token = task_log_id.set("test-trip")
            try:
                for name in ("travel_agent.events.agent.weather", "travel_agent.events.llm.LLM",
                             "skill.poi_search", "travel_agent.mcp_clients.manager", "travel_agent.memory.startup"):
                    handler.handle(logging.LogRecord(name, logging.INFO, "", 0, "查询完成", (), None))
                handler.handle(logging.LogRecord("travel_agent.api.server", logging.ERROR, "", 0, "任务失败", (), None))
            finally:
                task_log_id.reset(token)
                handler.close()

            self.assertEqual({entry.name for entry in directory.iterdir()},
                             {"agent", "llm", "skill", "mcp", "storage", "api", "errors"})
            records = [json.loads(path.read_text(encoding="utf-8")) for path in directory.glob("*/*.jsonl")]
            self.assertTrue(all(event["task_id"] == "test-trip" for event in records))
            self.assertEqual(sum(event["message"] == "任务失败" for event in records), 2)

    def test_access_log_appends_and_partitions_by_date(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            access = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s %s %s %s %s",
                                       ("localhost", "GET", "/api/locations?private=value", "1.1", 200), None)
            access.created = datetime(2026, 12, 6, tzinfo=timezone.utc).timestamp()
            for _ in range(2):
                handler = CategoryFileHandler(directory)
                handler.handle(access)
                handler.close()
            access.created = datetime(2026, 12, 7, tzinfo=timezone.utc).timestamp()
            handler = CategoryFileHandler(directory)
            handler.handle(access)
            handler.close()

            first, second = sorted((directory / "access").glob("*.jsonl"))
            self.assertTrue(first.name.startswith("2026-12-06-"))
            self.assertTrue(second.name.startswith("2026-12-07-"))
            stored = first.read_text(encoding="utf-8")
            records = [json.loads(line) for line in stored.splitlines()]
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["path"], "/api/locations")
            self.assertEqual(records[0]["status"], 200)
            self.assertNotIn("private", stored)
