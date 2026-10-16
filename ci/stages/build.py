"""Build stage — Rust + Python builds."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..config import PROJECT_ROOT, RUST_PROFILE
from ..logger import setup_logger

logger = setup_logger("ci.stage.build")


class BuildStage:
    """Build Rust workspace and Python package."""

    def __init__(self, cache_manager=None, skip_rust: bool = False, skip_python: bool = False):
        self.cache_manager = cache_manager
        self.skip_rust = skip_rust
        self.skip_python = skip_python

    def run(self) -> bool:
        """Run all builds. Returns True if all succeed."""
        results = []
        if not self.skip_rust:
            results.append(self._build_rust())
        if not self.skip_python:
            results.append(self._build_python())
        return all(results)

    def _build_rust(self) -> bool:
        """Build Rust workspace in release mode."""
        # Check cache
        if self.cache_manager and self.cache_manager.is_rust_cache_valid():
            logger.info("Rust cache valid — skipping build")
            return True

        logger.info("Building Rust workspace (release)...")
        try:
            result = subprocess.run(
                ["cargo", "build", "--workspace", "--release"],
                capture_output=True, text=True, timeout=600,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.error("Rust build FAILED")
                if result.stderr:
                    for line in result.stderr.strip().split("\n")[-10:]:
                        logger.error(f"  {line}")
                return False
            logger.info("Rust build OK")
            if self.cache_manager:
                self.cache_manager.save_rust_cache()
            return True
        except FileNotFoundError:
            logger.error("cargo not found — cannot build Rust")
            return False
        except subprocess.TimeoutExpired:
            logger.error("Rust build timed out (600s)")
            return False

    def _build_python(self) -> bool:
        """Build Python package."""
        if self.cache_manager and self.cache_manager.is_python_cache_valid():
            logger.info("Python cache valid — skipping build")
            return True

        logger.info("Building Python package...")
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-e", ".", "--no-deps"],
                capture_output=True, text=True, timeout=120,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.error("Python build FAILED")
                if result.stderr:
                    for line in result.stderr.strip().split("\n")[-5:]:
                        logger.error(f"  {line}")
                return False
            logger.info("Python build OK")
            if self.cache_manager:
                self.cache_manager.save_python_cache()
            return True
        except subprocess.TimeoutExpired:
            logger.error("Python build timed out")
            return False
