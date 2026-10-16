"""Report stage — generate pipeline reports."""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import PROJECT_ROOT, get_git_info
from ..logger import setup_logger

logger = setup_logger("ci.stage.report")


class ReportStage:
    """Generate pipeline execution reports."""

    def __init__(self, output_dir: Path | None = None):
        self.output_dir = output_dir or (PROJECT_ROOT / ".ci_reports")
        self.output_dir.mkdir(exist_ok=True)
        self._stage_results: list[dict[str, Any]] = []
        self._start_time: float = 0.0

    def record_stage(self, name: str, passed: bool, duration: float, details: str = "") -> None:
        """Record a stage result."""
        self._stage_results.append({
            "name": name,
            "passed": passed,
            "duration": duration,
            "details": details,
            "timestamp": datetime.now().isoformat(),
        })

    def set_start_time(self, start_time: float) -> None:
        self._start_time = start_time

    def run(self) -> bool:
        """Generate reports. Always succeeds."""
        total_duration = time.monotonic() - self._start_time if self._start_time else 0
        passed = sum(1 for s in self._stage_results if s["passed"])
        failed = len(self._stage_results) - passed

        report = {
            "timestamp": datetime.now().isoformat(),
            "git": get_git_info(),
            "total_duration_seconds": round(total_duration, 2),
            "stages_total": len(self._stage_results),
            "stages_passed": passed,
            "stages_failed": failed,
            "overall_status": "PASS" if failed == 0 else "FAIL",
            "stages": self._stage_results,
        }

        # JSON report
        json_path = self.output_dir / f"report_{datetime.now():%Y%m%d_%H%M%S}.json"
        json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        # Human-readable report
        txt_path = self.output_dir / f"report_{datetime.now():%Y%m%d_%H%M%S}.txt"
        lines = [
            "CI/CD Pipeline Report",
            "=" * 60,
            f"Timestamp: {report['timestamp']}",
            f"Git: {report['git'].get('branch', 'unknown')} @ {report['git'].get('short_commit', 'unknown')}",
            f"Duration: {total_duration:.2f}s",
            f"Status: {report['overall_status']}",
            "-" * 60,
        ]
        for stage in self._stage_results:
            status = "PASS" if stage["passed"] else "FAIL"
            lines.append(f"  [{status}] {stage['name']}: {stage['duration']:.2f}s {stage['details']}")
        lines.append("=" * 60)
        txt_path.write_text("\n".join(lines), encoding="utf-8")

        logger.info(f"Report saved: {json_path.name}")
        return True
