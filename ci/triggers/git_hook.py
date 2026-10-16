"""Git pre-commit hook — runs pipeline before commits."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..config import PROJECT_ROOT
from ..logger import setup_logger

logger = setup_logger("ci.trigger.git_hook")

HOOK_CONTENT = """#!/bin/sh
# VM-Harness pre-commit hook
echo "Running CI/CD pre-commit checks..."
cd "{project_root}"
python -m ci --skip package --skip report
if [ $? -ne 0 ]; then
    echo "CI checks FAILED - commit aborted"
    exit 1
fi
echo "CI checks PASSED"
exit 0
"""


def install_hook() -> bool:
    """Install the pre-commit hook."""
    hook_dir = PROJECT_ROOT / ".git" / "hooks"
    hook_file = hook_dir / "pre-commit"

    if not hook_dir.exists():
        logger.warning("No .git directory found - not a git repo")
        return False

    content = HOOK_CONTENT.format(project_root=str(PROJECT_ROOT))
    hook_file.write_text(content, encoding="utf-8")
    hook_file.chmod(0o755)
    logger.info(f"Pre-commit hook installed: {hook_file}")
    return True


def run_hook() -> bool:
    """Run the pre-commit checks."""
    logger.info("Running pre-commit CI checks...")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "ci", "--skip", "package,report"],
            capture_output=True, text=True, timeout=300,
            cwd=PROJECT_ROOT,
        )
        if result.returncode != 0:
            logger.error("Pre-commit checks FAILED - commit aborted")
            return False
        logger.info("Pre-commit checks PASSED")
        return True
    except Exception as e:
        logger.error(f"Pre-commit hook error: {e}")
        return False
