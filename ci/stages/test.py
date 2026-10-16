"""Test stage — Rust + Python tests."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..config import PROJECT_ROOT, TEST_TIMEOUT
from ..logger import setup_logger

logger = setup_logger("ci.stage.test")


class TestStage:
    """Run all tests."""

    def __init__(self, cache_manager=None, skip_rust: bool = False, skip_python: bool = False):
        self.cache_manager = cache_manager
        self.skip_rust = skip_rust
        self.skip_python = skip_python

    def run(self) -> bool:
        """Run all tests. Returns True if all pass."""
        results = []
        if not self.skip_rust:
            results.append(self._test_rust())
        if not self.skip_python:
            results.append(self._test_python())
        return all(results)

    def _test_rust(self) -> bool:
        """Run Rust tests."""
        logger.info("Running Rust tests...")
        try:
            result = subprocess.run(
                ["cargo", "test", "--workspace"],
                capture_output=True, text=True, timeout=TEST_TIMEOUT,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.error("Rust tests FAILED")
                if result.stdout:
                    for line in result.stdout.strip().split("\n")[-10:]:
                        logger.error(f"  {line}")
                return False
            # Parse test count
            if result.stdout:
                for line in result.stdout.split("\n"):
                    if "test result:" in line:
                        logger.info(f"  {line.strip()}")
            logger.info("Rust tests OK")
            return True
        except FileNotFoundError:
            logger.warning("cargo not found — skipping Rust tests")
            return True
        except subprocess.TimeoutExpired:
            logger.error("Rust tests timed out")
            return False

    def _test_python(self) -> bool:
        """Run Python tests."""
        if self.cache_manager and self.cache_manager.is_test_cache_valid():
            logger.info("Test cache valid — skipping Python tests")
            return True

        logger.info("Running Python tests...")
        venv_python = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
        python_exe = str(venv_python) if venv_python.exists() else sys.executable

        try:
            result = subprocess.run(
                [python_exe, "-m", "pytest", "tests/", "-q", "--tb=short",
                 "--timeout=120", "--no-header"],
                capture_output=True, text=True, timeout=TEST_TIMEOUT * 4,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.error("Python tests FAILED")
                if result.stdout:
                    for line in result.stdout.strip().split("\n")[-15:]:
                        logger.error(f"  {line}")
                return False
            # Parse test count
            if result.stdout:
                for line in result.stdout.split("\n"):
                    if "passed" in line and "failed" in line:
                        logger.info(f"  {line.strip()}")
                        break
            logger.info("Python tests OK")
            if self.cache_manager:
                self.cache_manager.save_test_cache()
            return True
        except subprocess.TimeoutExpired:
            logger.error("Python tests timed out")
            return False
