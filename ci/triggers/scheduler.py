"""Scheduled pipeline trigger — runs pipeline at configured intervals."""
from __future__ import annotations

import schedule
import time
from datetime import datetime

from ..config import PROJECT_ROOT
from ..logger import setup_logger

logger = setup_logger("ci.trigger.scheduler")


def run_scheduled(interval_minutes: int = 60) -> None:
    """Run pipeline on a schedule."""
    logger.info(f"Starting scheduled pipeline (every {interval_minutes} minutes)")
    logger.info(f"  Started at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    logger.info("Press Ctrl+C to stop")

    def job():
        logger.info(f"Scheduled run at {datetime.now():%Y-%m-%d %H:%M:%S}")
        from ..pipeline import CICDPipeline
        pipeline = CICDPipeline()
        result = pipeline.run()
        if result.overall_passed:
            logger.info("Scheduled pipeline PASSED")
        else:
            logger.error("Scheduled pipeline FAILED")

    # Run immediately, then on schedule
    job()
    schedule.every(interval_minutes).minutes.do(job)

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Scheduler stopped")
