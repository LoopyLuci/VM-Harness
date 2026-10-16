"""Preflight checks — validate environment before pipeline runs."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import MINIMUM_FREE_SPACE_MB, PROJECT_ROOT
from .logger import setup_logger

logger = setup_logger("ci.preflight")


@dataclass
class CheckResult:
    """Result of a single preflight check."""
    name: str
    passed: bool
    message: str
    fix_hint: str = ""
    severity: str = "error"  # "error" or "warning"


@dataclass
class PreflightReport:
    """Aggregated preflight results."""
    results: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results if r.severity == "error")

    @property
    def warnings(self) -> list[CheckResult]:
        return [r for r in self.results if r.passed and r.severity == "warning"]

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed]

    def summary(self) -> str:
        lines = ["Preflight Report:", "=" * 50]
        for r in self.results:
            status = "PASS" if r.passed else "FAIL"
            lines.append(f"  [{status}] {r.name}: {r.message}")
            if not r.passed and r.fix_hint:
                lines.append(f"         Fix: {r.fix_hint}")
        lines.append("=" * 50)
        lines.append(f"Total: {len(self.results)} checks, {len(self.failures)} failures")
        return "\n".join(lines)


def _check_command(name: str, cmd: list[str]) -> tuple[bool, str]:
    """Check if a command exists and runs."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=10,
            cwd=PROJECT_ROOT,
        )
        version = result.stdout.strip().split("\n")[0] if result.stdout.strip() else "unknown"
        return True, version
    except FileNotFoundError:
        return False, "not found"
    except Exception as e:
        return False, str(e)


def check_python() -> CheckResult:
    """Check Python version and venv."""
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    required = (3, 11)
    current = (sys.version_info.major, sys.version_info.minor)
    if current < required:
        return CheckResult(
            "Python", False, f"found {version}, need >={required[0]}.{required[1]}",
            fix_hint="Install Python 3.11+ from python.org",
        )
    # Check venv
    venv = PROJECT_ROOT / ".venv"
    if not venv.exists():
        return CheckResult(
            "Python", True, f"{version} (no .venv — will use system Python)",
            severity="warning",
            fix_hint="Run: python -m venv .venv",
        )
    return CheckResult("Python", True, f"{version} (.venv found)")


def check_rust() -> CheckResult:
    """Check Rust toolchain."""
    ok, version = _check_command("Rust", ["rustc", "--version"])
    if not ok:
        return CheckResult(
            "Rust", False, "rustc not found",
            fix_hint="Install Rust from https://rustup.rs/",
        )
    ok, cargo = _check_command("Cargo", ["cargo", "--version"])
    if not ok:
        return CheckResult("Rust", False, "cargo not found")
    return CheckResult("Rust", True, f"{version} / {cargo}")


def check_git() -> CheckResult:
    """Check Git installation."""
    ok, version = _check_command("Git", ["git", "--version"])
    if not ok:
        return CheckResult("Git", False, "git not found")
    return CheckResult("Git", True, version)


def check_disk_space() -> CheckResult:
    """Check available disk space."""
    try:
        usage = shutil.disk_usage(PROJECT_ROOT)
        free_mb = usage.free // (1024 * 1024)
        if free_mb < MINIMUM_FREE_SPACE_MB:
            return CheckResult(
                "Disk Space", False, f"{free_mb}MB free, need {MINIMUM_FREE_SPACE_MB}MB",
                fix_hint="Free up disk space",
            )
        return CheckResult("Disk Space", True, f"{free_mb}MB free")
    except Exception as e:
        return CheckResult("Disk Space", False, str(e))


def check_project_structure() -> CheckResult:
    """Verify project structure is intact."""
    required = [
        PROJECT_ROOT / "Cargo.toml",
        PROJECT_ROOT / "pyproject.toml",
        PROJECT_ROOT / "src",
        PROJECT_ROOT / "tests",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        return CheckResult(
            "Project Structure", False, f"missing: {', '.join(missing)}",
        )
    return CheckResult("Project Structure", True, "all required files present")


def check_rust_deps() -> CheckResult:
    """Check Rust dependencies are available (offline check)."""
    target_dir = PROJECT_ROOT / "target"
    if not target_dir.exists():
        return CheckResult(
            "Rust Deps", True, "no target/ yet — will build from scratch",
            severity="warning",
        )
    # Check if Cargo.lock exists
    lock = PROJECT_ROOT / "Cargo.lock"
    if not lock.exists():
        return CheckResult(
            "Rust Deps", True, "no Cargo.lock — dependencies may shift",
            severity="warning",
        )
    return CheckResult("Rust Deps", True, "target/ and Cargo.lock present")


def check_python_deps() -> CheckResult:
    """Check Python dependencies are installed."""
    try:
        import pytest  # noqa: F401
        return CheckResult("Python Deps", True, "pytest available")
    except ImportError:
        return CheckResult(
            "Python Deps", False, "pytest not installed",
            fix_hint="Run: .venv/Scripts/pip install -r requirements.txt",
        )


def check_port_available() -> CheckResult:
    """Check that port 8444 is available (for integration tests)."""
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 8444))
        sock.close()
        return CheckResult("Port 8444", True, "available")
    except OSError:
        return CheckResult(
            "Port 8444", True, "in use — integration tests may conflict",
            severity="warning",
            fix_hint="Kill the process using port 8444",
        )


def run_all_checks() -> PreflightReport:
    """Run all preflight checks."""
    checks: list[Callable[[], CheckResult]] = [
        check_python,
        check_rust,
        check_git,
        check_disk_space,
        check_project_structure,
        check_rust_deps,
        check_python_deps,
        check_port_available,
    ]
    report = PreflightReport()
    for check_fn in checks:
        result = check_fn()
        status = "PASS" if result.passed else "FAIL"
        logger.info(f"  [{status}] {result.name}: {result.message}")
        report.results.append(result)
    return report
