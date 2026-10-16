"""Structured logging for the CI/CD pipeline."""
from __future__ import annotations

import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import TextIO

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_ROOT / ".ci_logs"
LOG_DIR.mkdir(exist_ok=True)


class ColoredFormatter(logging.Formatter):
    """Log formatter with ANSI colors."""

    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",      # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",     # Red
        "CRITICAL": "\033[35m",  # Magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        timestamp = datetime.fromtimestamp(record.created).strftime("%H:%M:%S.%f")[:-3]
        msg = f"{color}[{timestamp}] {record.levelname:8s}{self.RESET} {record.getMessage()}"
        if record.exc_info:
            msg += "\n" + self.formatException(record.exc_info)
        return msg


def setup_logger(
    name: str = "ci",
    level: int = logging.INFO,
    log_to_file: bool = True,
    use_colors: bool = True,
) -> logging.Logger:
    """Configure and return a logger."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.handlers.clear()

    # Console handler
    handler: logging.Handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    if use_colors and sys.stdout.isatty():
        handler.setFormatter(ColoredFormatter())
    else:
        handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)-8s %(message)s"))
    logger.addHandler(handler)

    # File handler
    if log_to_file:
        log_file = LOG_DIR / f"ci_{datetime.now():%Y%m%d_%H%M%S}.log"
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        ))
        logger.addHandler(file_handler)

    return logger


class StageTimer:
    """Context manager for timing pipeline stages."""

    def __init__(self, logger: logging.Logger, stage_name: str):
        self.logger = logger
        self.stage_name = stage_name
        self.start_time: float = 0.0
        self.end_time: float = 0.0

    def __enter__(self) -> StageTimer:
        self.start_time = time.monotonic()
        self.logger.info(f"=== Stage: {self.stage_name} ===")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.end_time = time.monotonic()
        duration = self.end_time - self.start_time
        if exc_type is None:
            self.logger.info(f"=== {self.stage_name} completed in {duration:.2f}s ===")
        else:
            self.logger.error(
                f"=== {self.stage_name} FAILED after {duration:.2f}s: {exc_val} ==="
            )
