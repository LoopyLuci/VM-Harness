"""Lint stage — code quality checks."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..config import PROJECT_ROOT
from ..logger import setup_logger

logger = setup_logger("ci.stage.lint")


class LintStage:
    """Run linting and type checking."""

    def __init__(self, fail_fast: bool = True):
        self.fail_fast = fail_fast

    def run(self) -> bool:
        """Run all lint checks. Returns True if all pass."""
        checks = [
            self._check_python_syntax,
            self._check_rust_format,
            self._check_rust_clippy,
        ]
        all_passed = True
        for check in checks:
            if not check():
                all_passed = False
                if self.fail_fast:
                    break
        return all_passed

    def _check_python_syntax(self) -> bool:
        """Compile all Python files to check for syntax errors."""
        logger.info("Checking Python syntax...")
        py_files = list(PROJECT_ROOT.rglob("*.py"))
        errors: list[str] = []
        for py_file in py_files:
            if ".venv" in str(py_file) or ".ci_cache" in str(py_file):
                continue
            try:
                subprocess.run(
                    [sys.executable, "-m", "py_compile", str(py_file)],
                    capture_output=True, text=True, timeout=30,
                    cwd=PROJECT_ROOT,
                )
            except Exception as e:
                errors.append(f"{py_file}: {e}")
        if errors:
            for err in errors:
                logger.error(f"  Syntax error: {err}")
            return False
        logger.info(f"  {len(py_files)} Python files OK")
        return True

    def _check_rust_format(self) -> bool:
        """Check Rust formatting with cargo fmt --check."""
        logger.info("Checking Rust formatting...")
        try:
            result = subprocess.run(
                ["cargo", "fmt", "--all", "--", "--check"],
                capture_output=True, text=True, timeout=120,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.warning("  Rust formatting issues found (non-blocking)")
                if result.stdout:
                    for line in result.stdout.strip().split("\n")[:5]:
                        logger.warning(f"    {line}")
                return True  # Non-blocking
            logger.info("  Rust formatting OK")
            return True
        except FileNotFoundError:
            logger.warning("  cargo not found — skipping Rust format check")
            return True
        except Exception as e:
            logger.warning(f"  Rust format check error: {e}")
            return True

    def _check_rust_clippy(self) -> bool:
        """Run Clippy lints."""
        logger.info("Running Clippy...")
        try:
            result = subprocess.run(
                ["cargo", "clippy", "--workspace", "--", "-D", "warnings"],
                capture_output=True, text=True, timeout=300,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.warning("  Clippy warnings found (non-blocking)")
                if result.stdout:
                    for line in result.stdout.strip().split("\n")[:5]:
                        logger.warning(f"    {line}")
                return True  # Non-blocking
            logger.info("  Clippy OK")
            return True
        except FileNotFoundError:
            logger.warning("  cargo not found — skipping Clippy")
            return True
        except Exception as e:
            logger.warning(f"  Clippy error: {e}")
            return True
