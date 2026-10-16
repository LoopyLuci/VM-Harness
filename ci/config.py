"""CI/CD pipeline configuration."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RUST_CRATES_DIR = PROJECT_ROOT / "crates"
PYTHON_SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
CI_DIR = PROJECT_ROOT / "ci"

# Cache directory for build artifacts
CACHE_DIR = PROJECT_ROOT / ".ci_cache"
CACHE_DIR.mkdir(exist_ok=True)

# Minimum free disk space required (MINIMUM_FREE_SPACE_MB)
MINIMUM_FREE_SPACE_MB = 2048

# Test timeout in seconds
TEST_TIMEOUT = 300

# Rust build profile
RUST_PROFILE = "release"

# Python interpreter
PYTHON_EXECUTABLE = os.environ.get("PYTHON", "python")

# Pipeline stages
STAGES = [
    "preflight",
    "lint",
    "build-rust",
    "build-python",
    "test-rust",
    "test-python",
    "test-integration",
    "package",
    "report",
]


@dataclass
class PipelineConfig:
    """Runtime pipeline configuration."""
    stages: list[str] = field(default_factory=lambda: list(STAGES))
    skip_stages: list[str] = field(default_factory=list)
    fail_fast: bool = True
    verbose: bool = False
    parallel: bool = True
    cache_enabled: bool = True
    notify_on_failure: bool = True
    notify_on_success: bool = False
    max_retries: int = 1
    timeout: int = TEST_TIMEOUT

    @classmethod
    def from_env(cls) -> PipelineConfig:
        """Build config from environment variables."""
        skip = os.environ.get("CI_SKIP", "")
        skip_stages = [s.strip() for s in skip.split(",") if s.strip()]
        return cls(
            skip_stages=skip_stages,
            fail_fast=os.environ.get("CI_FAIL_FAST", "1") != "0",
            verbose=os.environ.get("CI_VERBOSE", "0") == "1",
            parallel=os.environ.get("CI_PARALLEL", "1") != "0",
            cache_enabled=os.environ.get("CI_CACHE", "1") != "0",
            notify_on_failure=os.environ.get("CI_NOTIFY_FAIL", "1") == "1",
            notify_on_success=os.environ.get("CI_NOTIFY_SUCCESS", "0") == "1",
            max_retries=int(os.environ.get("CI_MAX_RETRIES", "1")),
        )


def get_git_info() -> dict[str, Any]:
    """Get current git state."""
    info: dict[str, Any] = {}
    try:
        info["branch"] = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL,
        ).strip()
        info["commit"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL,
        ).strip()
        info["short_commit"] = info["commit"][:8]
        info["dirty"] = bool(subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL,
        ).strip())
        info["tag"] = subprocess.check_output(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL,
        ).strip() or None
    except Exception:
        pass
    return info
