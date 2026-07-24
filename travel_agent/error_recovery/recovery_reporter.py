# error_recovery/recovery_reporter.py
"""恢复报告器 — 记录每次恢复尝试的结果"""

import json
import os
from datetime import datetime, timezone
from typing import Optional

from .models import ErrorRecord


class RecoveryReport:
    """单次恢复结果报告"""

    def __init__(
        self,
        error_id: str = "",
        error_type: str = "",
        agent_name: str = "",
        skill_name: str = "",
    ):
        self.error_id = error_id
        self.error_type = error_type
        self.agent_name = agent_name
        self.skill_name = skill_name
        self.root_cause: str = ""
        self.strategy: str = ""
        self.retry_count: int = 0
        self.success: bool = False
        self.result_summary: str = ""
        self.timestamp: str = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        """将恢复报告转为字典。"""
        return {
            "error_id": self.error_id,
            "error_type": self.error_type,
            "agent_name": self.agent_name,
            "skill_name": self.skill_name,
            "root_cause": self.root_cause,
            "strategy": self.strategy,
            "retry_count": self.retry_count,
            "success": self.success,
            "result_summary": self.result_summary,
            "timestamp": self.timestamp,
        }


class RecoveryReporter:
    """恢复报告器

    用法:
        reporter = RecoveryReporter()
        report = reporter.create_report(error_record, strategy, retry_count, success)
        reporter.log(report)
    """

    def __init__(self, log_dir: str = None):
        if log_dir is None:
            log_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                "logs", "recoveries"
            )
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)

    def create_report(
        self,
        error_record: ErrorRecord,
        strategy: str = "",
        root_cause: str = "",
        retry_count: int = 0,
        success: bool = False,
        result_summary: str = "",
    ) -> RecoveryReport:
        """创建恢复报告"""
        report = RecoveryReport(
            error_id=error_record.error_id,
            error_type=error_record.error_type if isinstance(error_record.error_type, str)
            else error_record.error_type.value,
            agent_name=error_record.agent_name,
            skill_name=error_record.skill_name,
        )
        report.root_cause = root_cause
        report.strategy = strategy
        report.retry_count = retry_count
        report.success = success
        report.result_summary = result_summary
        return report

    def log(self, report: RecoveryReport):
        """记录恢复报告到文件"""
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filepath = os.path.join(self.log_dir, f"{date_str}.jsonl")
        line = json.dumps(report.to_dict(), ensure_ascii=False) + "\n"
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(line)

    def get_session_stats(self) -> dict:
        """获取恢复统计（当日）"""
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filepath = os.path.join(self.log_dir, f"{date_str}.jsonl")
        if not os.path.isfile(filepath):
            return {"total": 0, "success": 0, "failed": 0, "by_strategy": {}}

        total = 0
        success = 0
        by_strategy = {}
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line.strip())
                    total += 1
                    if r.get("success"):
                        success += 1
                    s = r.get("strategy", "unknown")
                    by_strategy[s] = by_strategy.get(s, 0) + 1
                except json.JSONDecodeError:
                    continue

        return {
            "total": total,
            "success": success,
            "failed": total - success,
            "success_rate": round(success / total, 2) if total > 0 else 0,
            "by_strategy": by_strategy,
        }


# 全局单例
_reporter: Optional[RecoveryReporter] = None


def get_reporter() -> RecoveryReporter:
    global _reporter
    if _reporter is None:
        _reporter = RecoveryReporter()
    return _reporter
