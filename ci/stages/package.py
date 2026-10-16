"""Package stage — create distributable artifacts."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from ..config import PROJECT_ROOT
from ..logger import setup_logger

logger = setup_logger("ci.stage.package")


class PackageStage:
    """Create distribution artifacts."""

    def __init__(self, output_dir: Path | None = None):
        self.output_dir = output_dir or (PROJECT_ROOT / "dist")
        self.output_dir.mkdir(exist_ok=True)

    def run(self) -> bool:
        """Create all artifacts. Returns True on success."""
        results = []
        results.append(self._package_python_wheel())
        results.append(self._package_rust_binaries())
        results.append(self._create_version_info())
        return all(results)

    def _package_python_wheel(self) -> bool:
        """Build Python wheel."""
        logger.info("Building Python wheel...")
        venv_python = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
        python_exe = str(venv_python) if venv_python.exists() else sys.executable
        try:
            result = subprocess.run(
                [python_exe, "-m", "pip", "wheel", ".", "--no-deps", "-w", str(self.output_dir)],
                capture_output=True, text=True, timeout=120,
                cwd=PROJECT_ROOT,
            )
            if result.returncode != 0:
                logger.error("Wheel build FAILED")
                if result.stderr:
                    for line in result.stderr.strip().split("\n")[-5:]:
                        logger.error(f"  {line}")
                return False
            logger.info("Wheel built OK")
            return True
        except Exception as e:
            logger.error(f"Wheel build error: {e}")
            return False

    def _package_rust_binaries(self) -> bool:
        """Copy Rust release binaries to dist/."""
        logger.info("Packaging Rust binaries...")
        target_dir = PROJECT_ROOT / "target" / "release"
        if not target_dir.exists():
            logger.warning("No Rust release binaries found — skipping")
            return True
        copied = 0
        for exe in target_dir.glob("*.exe"):
            dest = self.output_dir / exe.name
            shutil.copy2(exe, dest)
            copied += 1
            logger.info(f"  Copied: {exe.name}")
        for dll in target_dir.glob("*.dll"):
            dest = self.output_dir / dll.name
            shutil.copy2(dll, dest)
            copied += 1
            logger.info(f"  Copied: {dll.name}")
        logger.info(f"Packaged {copied} Rust artifacts")
        return True

    def _create_version_info(self) -> bool:
        """Create version info file."""
        logger.info("Creating version info...")
        try:
            from ..config import get_git_info
            git_info = get_git_info()
            version_file = self.output_dir / "version_info.txt"
            lines = [
                f"Build: {datetime.now():%Y-%m-%d %H:%M:%S}",
                f"Git Branch: {git_info.get('branch', 'unknown')}",
                f"Git Commit: {git_info.get('commit', 'unknown')}",
                f"Git Tag: {git_info.get('tag', 'none')}",
                f"Dirty: {git_info.get('dirty', False)}",
            ]
            version_file.write_text("\n".join(lines), encoding="utf-8")
            logger.info(f"Version info: {git_info.get('short_commit', 'unknown')}")
            return True
        except Exception as e:
            logger.error(f"Version info error: {e}")
            return False
