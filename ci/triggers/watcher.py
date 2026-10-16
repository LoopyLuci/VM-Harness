"""File system watcher trigger — runs pipeline on file changes."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from ..config import PROJECT_ROOT
from ..logger import setup_logger

logger = setup_logger("ci.trigger.watcher")

WATCHED_DIRS = ["src", "tests", "crates", "scripts", "gui"]
WATCHED_EXTENSIONS = {".py", ".rs", ".toml", ".yaml", ".yml"}
DEBOUNCE_SECONDS = 5


def run_watcher() -> None:
    """Watch for file changes and trigger pipeline."""
    logger.info("Starting file watcher...")
    logger.info(f"  Watching: {', '.join(WATCHED_DIRS)}")
    logger.info(f"  Extensions: {', '.join(WATCHED_EXTENSIONS)}")
    logger.info(f"  Debounce: {DEBOUNCE_SECONDS}s")
    logger.info("Press Ctrl+C to stop")

    # Track file modification times
    file_mtimes: dict[Path, float] = {}

    def scan_files() -> list[Path]:
        """Scan for files to watch."""
        files = []
        for dir_name in WATCHED_DIRS:
            dir_path = PROJECT_ROOT / dir_name
            if dir_path.exists():
                for ext in WATCHED_EXTENSIONS:
                    files.extend(dir_path.rglob(f"*{ext}"))
        return files

    # Initial scan
    for f in scan_files():
        try:
            file_mtimes[f] = f.stat().st_mtime
        except OSError:
            pass

    logger.info(f"  Tracking {len(file_mtimes)} files")

    try:
        while True:
            time.sleep(1)
            changed: list[Path] = []
            for f in scan_files():
                try:
                    mtime = f.stat().st_mtime
                    if f not in file_mtimes:
                        file_mtimes[f] = mtime
                    elif mtime > file_mtimes[f] + DEBOUNCE_SECONDS:
                        file_mtimes[f] = mtime
                        changed.append(f)
                except OSError:
                    pass

            if changed:
                logger.info(f"Detected {len(changed)} file change(s):")
                for f in changed[:5]:
                    logger.info(f"  {f.relative_to(PROJECT_ROOT)}")
                if len(changed) > 5:
                    logger.info(f"  ... and {len(changed) - 5} more")
                logger.info("Triggering pipeline...")
                from ..pipeline import CICDPipeline
                pipeline = CICDPipeline()
                result = pipeline.run()
                if result.overall_passed:
                    logger.info("Pipeline PASSED")
                else:
                    logger.error("Pipeline FAILED")

    except KeyboardInterrupt:
        logger.info("Watcher stopped")
